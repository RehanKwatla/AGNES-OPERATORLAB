import hashlib
import io
import os
import platform
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from app.engine.benchmarking.memory import RSS_MEANING, TRACEMALLOC_MEANING, rss_to_bytes
from app.engine.benchmarking.statistics import runtime_improvement_percent, speedup, summarize
from app.engine.benchmarking.timer import DEVICE, TIMING_METHOD
from app.engine.operators.layer_norm import EPS as LAYER_NORM_EPS
from app.engine.operators.registry import get_operator
from app.engine.sandbox import WorkerResult, run_worker, sandbox_backend, validate_worker_measurement
from app.engine.isolation import SandboxUnavailable
from app.engine.schemas import CaseReport, MemoryStats, OutputMeta, RunReport, SampleStats
from app.engine.verification.comparator import compare
from app.engine.verification.test_cases import MatrixCase, build_dense_case, build_sparse_cases

MAX_DIMENSION = 512
MAX_SOURCE_CHARS = 200_000
MAX_SAMPLES = 20
MAX_WARMUP = 5
MAX_TIMEOUT_SECONDS = 120.0
MAX_MEMORY_BYTES = 4 * 1024 * 1024 * 1024
ALLOWED_DTYPES = {"float32", "float64"}


def _environment() -> dict:
    blas = "unknown"
    try:
        info = np.show_config(mode="dicts")
        build = info.get("Build Dependencies", {}).get("blas", {})
        if isinstance(build, dict):
            blas = str(build.get("name") or "unknown")
        else:
            blas = str(build)
    except Exception:
        blas = "unknown"
    load_average = None
    load_average_status = "unavailable"
    try:
        load_average = [float(value) for value in os.getloadavg()]
        load_average_status = "observed"
    except (AttributeError, OSError):
        pass

    effective_cpu_count = os.cpu_count()
    try:
        effective_cpu_count = len(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        pass

    memory_available_bytes = None
    memory_total_bytes = None
    memory_status = "unavailable"
    try:
        for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
            if line.startswith("MemAvailable:"):
                memory_available_bytes = int(line.split()[1]) * 1024
            elif line.startswith("MemTotal:"):
                memory_total_bytes = int(line.split()[1]) * 1024
        if memory_available_bytes is not None:
            memory_status = "observed_from_proc_meminfo"
    except (OSError, ValueError, IndexError):
        pass

    host_runnable_processes = None
    host_process_count = None
    try:
        process_field = Path("/proc/loadavg").read_text(encoding="ascii").split()[3]
        runnable, total_processes = process_field.split("/", 1)
        host_runnable_processes = int(runnable)
        host_process_count = int(total_processes)
    except (OSError, ValueError, IndexError):
        pass

    cpu_frequency_mhz = None
    cpu_frequency_status = "unavailable"
    try:
        khz = int(Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq").read_text(encoding="ascii").strip())
        if khz > 0:
            cpu_frequency_mhz = khz / 1000.0
            cpu_frequency_status = "observed_from_scaling_cur_freq"
    except (OSError, ValueError):
        pass

    return {
        "python": platform.python_version(),
        "os": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor() or "unknown",
        "numpy": np.__version__,
        "scipy": __import__("scipy").__version__,
        "blas": blas,
        "timing_method": TIMING_METHOD,
        "device": DEVICE,
        "sandbox": "not-executed",
        "sandbox_capability": sandbox_backend(),
        "candidate_code_imported_in_api_process": False,
        "host_load_average_1m": None if load_average is None else load_average[0],
        "host_load_average_5m": None if load_average is None else load_average[1],
        "host_load_average_15m": None if load_average is None else load_average[2],
        "host_load_average_status": load_average_status,
        "host_cpu_count": os.cpu_count(),
        "effective_cpu_count": effective_cpu_count,
        "memory_available_bytes": memory_available_bytes,
        "memory_total_bytes": memory_total_bytes,
        "memory_observation_status": memory_status,
        "host_runnable_processes": host_runnable_processes,
        "host_process_count": host_process_count,
        "cpu_frequency_mhz": cpu_frequency_mhz,
        "cpu_frequency_status": cpu_frequency_status,
    }


def _reject(operator: str, configuration: dict, reason: str) -> RunReport:
    return RunReport(
        run_id=str(uuid.uuid4()),
        operator=operator,
        execution_status="rejected",
        verification_status="not_run",
        rejection_reason=reason,
        configuration=configuration,
        cases=[],
        max_absolute_error=None,
        max_relative_error=None,
        mean_absolute_error=None,
        baseline_runtime=None,
        candidate_runtime=None,
        speedup=None,
        runtime_improvement_percent=None,
        environment=_environment(),
        baseline_source_sha256=None,
        candidate_source_sha256=None,
    )


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _memory(result: WorkerResult) -> MemoryStats:
    rss = None if result.ru_maxrss is None else rss_to_bytes(result.ru_maxrss)
    return MemoryStats(
        peak_rss_bytes=rss,
        peak_rss_meaning=RSS_MEANING,
        peak_tracemalloc_bytes=result.peak_tracemalloc,
        tracemalloc_meaning=TRACEMALLOC_MEANING,
    )


def _output_meta(result: WorkerResult) -> OutputMeta | None:
    if result.shape is None:
        return None
    return OutputMeta(shape=result.shape, dtype=result.dtype, nbytes=result.nbytes)


def _validate(configuration: dict, baseline_source: str, candidate_source: str) -> str | None:
    for key in ("rows", "cols", "inner"):
        value = configuration[key]
        if not isinstance(value, int) or isinstance(value, bool) or value < 1 or value > MAX_DIMENSION:
            return f"{key} must be an integer from 1 to {MAX_DIMENSION}. Zero and negative dimensions are rejected."
    density = configuration["density"]
    if not isinstance(density, (int, float)) or isinstance(density, bool) or not 0 <= float(density) <= 1:
        return "density must be between 0 and 1."
    if configuration["dtype"] not in ALLOWED_DTYPES:
        return "dtype must be float32 or float64."
    if configuration["atol"] < 0 or configuration["rtol"] < 0:
        return "tolerances must be zero or positive."
    if not 1 <= configuration["samples"] <= MAX_SAMPLES:
        return f"samples must be from 1 to {MAX_SAMPLES}."
    if not 0 <= configuration["warmup"] <= MAX_WARMUP:
        return f"warmup must be from 0 to {MAX_WARMUP}."
    if not 0 < configuration["timeout_seconds"] <= MAX_TIMEOUT_SECONDS:
        return f"timeout_seconds must be greater than 0 and at most {MAX_TIMEOUT_SECONDS}."
    if not 0 < configuration["memory_bytes"] <= MAX_MEMORY_BYTES:
        return "memory_bytes must be positive and at most 4 GiB."
    if not baseline_source.strip() or not candidate_source.strip():
        return "Baseline and candidate source must be non-empty."
    if len(baseline_source) > MAX_SOURCE_CHARS or len(candidate_source) > MAX_SOURCE_CHARS:
        return "Source exceeds the 200000 character limit."
    return None


def _write_sparse(path: Path, case: MatrixCase) -> str:
    np.savez(
        path,
        a_data=case.a_data,
        a_indices=case.a_indices,
        a_indptr=case.a_indptr,
        a_shape=np.asarray(case.a_shape, dtype=np.int32),
        b_data=case.b_data,
        b_indices=case.b_indices,
        b_indptr=case.b_indptr,
        b_shape=np.asarray(case.b_shape, dtype=np.int32),
    )
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return digest


def _load_output(result: WorkerResult) -> np.ndarray | None:
    if result.output_bytes is None or result.returncode != 0 or result.timed_out:
        return None
    try:
        stream = io.BytesIO(result.output_bytes)
        output = np.load(stream, allow_pickle=False)
        if stream.tell() != len(result.output_bytes):
            return None
        if output.dtype.hasobject:
            return None
        return np.array(output, copy=True, order="C")
    except (OSError, ValueError, TypeError):
        return None


def _output_contract(matrix_format: str, input_path: Path) -> tuple[str, tuple[int, ...]]:
    """Return the operator's output dtype and shape from its trusted inputs."""
    with np.load(input_path, allow_pickle=False) as payload:
        if matrix_format == "csr":
            left_shape = tuple(int(value) for value in payload["a_shape"])
            right_shape = tuple(int(value) for value in payload["b_shape"])
            input_dtype = np.asarray(payload["a_data"]).dtype
            return input_dtype.name, (left_shape[0], right_shape[1])
        left = np.asarray(payload["a"])
        right = np.asarray(payload["b"])
    if matrix_format == "dense":
        return left.dtype.name, (left.shape[0], right.shape[1])
    if matrix_format == "vector":
        return left.dtype.name, (1,)
    if matrix_format in {"layer-norm", "scan"}:
        return left.dtype.name, left.shape
    if matrix_format == "reduction":
        return left.dtype.name, (1,)
    if matrix_format == "fft":
        return "complex128", left.shape
    if matrix_format == "fir":
        return left.dtype.name, (max(left.size, right.size),)
    if matrix_format == "fd":
        return left.dtype.name, (max(0, left.size - 2),)
    raise ValueError(f"No output contract for matrix format {matrix_format!r}.")


def _run_case(
    *,
    workdir: Path,
    matrix_format: str,
    entry_point: str,
    baseline_source: str,
    candidate_source: str,
    input_path: Path,
    input_sha256: str,
    case_name: str,
    dtype_name: str,
    atol: float,
    rtol: float,
    warmup: int,
    samples: int,
    timeout_seconds: float,
    memory_bytes: int,
) -> CaseReport:
    expected_dtype, expected_shape = _output_contract(matrix_format, input_path)
    logs: list[str] = []
    errors: list[str] = []
    workers: dict[str, WorkerResult] = {}
    sources = {"reference": None, "baseline": baseline_source, "candidate": candidate_source}
    for role in ("reference", "baseline", "candidate"):
        role_dir = workdir / role
        role_dir.mkdir()
        # The npz is addressed by name from the worker cwd, so each worker gets a copy.
        target = role_dir / input_path.name
        target.write_bytes(input_path.read_bytes())
        workers[role] = run_worker(
            workdir=role_dir,
            role=role,
            matrix_format=matrix_format,
            entry_point=entry_point,
            source=sources[role],
            input_path=target,
            warmup=warmup,
            samples=samples,
            timeout_seconds=timeout_seconds,
            memory_bytes=memory_bytes,
        )
        if workers[role].stdout:
            logs.append(f"[{role}] {workers[role].stdout}")
        if workers[role].stderr:
            errors.append(f"[{role}] {workers[role].stderr}")
    reference = _load_output(workers["reference"])
    baseline = _load_output(workers["baseline"])
    candidate = _load_output(workers["candidate"])
    candidate_worker = workers["candidate"]
    baseline_worker = workers["baseline"]
    reference_worker = workers["reference"]
    comparison = None
    baseline_comparison = None
    if reference is not None and candidate is not None:
        comparison = compare(
            candidate, reference, atol=atol, rtol=rtol,
            expected_dtype=expected_dtype, expected_shape=expected_shape,
        )
    if reference is not None and baseline is not None:
        baseline_comparison = compare(
            baseline, reference, atol=atol, rtol=rtol,
            expected_dtype=expected_dtype, expected_shape=expected_shape,
        )
        if not baseline_comparison.passed:
            errors.append("[baseline] Baseline output does not match the trusted reference, so no speedup is reported.")
    if candidate_worker.consistent is False:
        errors.append("[candidate] Two calls on the same input produced different outputs.")
    measurement_integrity = all(
        validate_worker_measurement(workers[role])
        for role in ("reference", "baseline", "candidate")
    )
    if not measurement_integrity:
        errors.append("[measurement] A worker measurement was incomplete or failed provenance validation; benchmark values are withheld.")
    all_exited = all(worker.returncode == 0 and not worker.timed_out for worker in workers.values())
    inconsistent = candidate_worker.consistent is False
    if any(worker.timed_out for worker in workers.values()):
        execution_status = "failed"
        verification_status = "error" if comparison is None else ("fail" if not comparison.passed or inconsistent else "error")
    elif comparison is None:
        execution_status = "failed"
        verification_status = "error"
    elif not comparison.passed or inconsistent:
        execution_status = "succeeded" if all_exited else "failed"
        verification_status = "fail"
    else:
        execution_status = "succeeded" if all_exited else "failed"
        verification_status = "pass"
    if not measurement_integrity:
        execution_status = "failed"
        verification_status = "error"
    baseline_matches = baseline_comparison is not None and baseline_comparison.passed
    publish_case = (
        execution_status == "succeeded"
        and verification_status == "pass"
        and baseline_matches
        and not inconsistent
        and measurement_integrity
    )
    baseline_stats: SampleStats | None = None
    candidate_stats: SampleStats | None = None
    if baseline is not None:
        baseline_stats = summarize(baseline_worker.samples, baseline_worker.warmup)
    if candidate is not None:
        candidate_stats = summarize(candidate_worker.samples, candidate_worker.warmup)
    output_preview = None
    if candidate is not None and candidate.ndim == 2:
        output_preview = [
            [float(value) if np.isfinite(value) else None for value in row]
            for row in candidate[:8, :8]
        ]
    baseline_median = None if baseline_stats is None else baseline_stats.median
    candidate_median = None if candidate_stats is None else candidate_stats.median
    exit_code = candidate_worker.returncode
    return CaseReport(
        name=case_name,
        execution_status=execution_status,
        verification_status=verification_status,
        max_absolute_error=None if comparison is None else comparison.max_absolute_error,
        max_relative_error=None if comparison is None else comparison.max_relative_error,
        mean_absolute_error=None if comparison is None else comparison.mean_absolute_error,
        shape_ok=False if comparison is None else comparison.shape_ok,
        dtype_ok=False if comparison is None else comparison.dtype_ok,
        has_nan=False if comparison is None else comparison.has_nan,
        has_inf=False if comparison is None else comparison.has_inf,
        reference_has_nan=False if comparison is None else comparison.reference_has_nan,
        reference_has_inf=False if comparison is None else comparison.reference_has_inf,
        exit_code=exit_code,
        stdout="\n".join(logs)[:16384],
        stderr="\n".join(errors)[:16384],
        baseline=baseline_stats,
        candidate=candidate_stats,
        baseline_memory=None if baseline is None else _memory(baseline_worker),
        candidate_memory=None if candidate is None else _memory(candidate_worker),
        baseline_output=None if baseline is None else _output_meta(baseline_worker),
        candidate_output=None if candidate is None else _output_meta(candidate_worker),
        candidate_output_preview=output_preview,
        speedup=speedup(baseline_median, candidate_median) if publish_case else None,
        runtime_improvement_percent=runtime_improvement_percent(baseline_median, candidate_median) if publish_case else None,
        input_sha256=input_sha256,
        resource_limits=candidate_worker.resource_limits or reference_worker.resource_limits,
        measurement_method="host_wall_process",
        measurement_verified=measurement_integrity,
        measurement_status=("MEASUREMENT_VERIFIED" if measurement_integrity else "MEASUREMENT_FAILED"),
        trusted_resource_usage={
            role: list(workers[role].resource_usage_samples or [])
            for role in ("reference", "baseline", "candidate")
        },
        reference_measurement_record_sha256=reference_worker.measurement_record_sha256,
        baseline_measurement_record_sha256=baseline_worker.measurement_record_sha256,
        candidate_measurement_record_sha256=candidate_worker.measurement_record_sha256,
    )


def _run_operator(
    operator: str,
    *,
    rows: int,
    cols: int,
    inner: int,
    density: float = 0.25,
    seed: int = 1,
    dtype: str = "float64",
    atol: float = 1e-6,
    rtol: float = 0.0,
    baseline_source: str | None = None,
    candidate_source: str,
    warmup: int = 1,
    samples: int = 3,
    timeout_seconds: float = 30.0,
    memory_bytes: int = 2 * 1024 * 1024 * 1024,
    include_suite: bool = True,
) -> RunReport:
    try:
        binding = get_operator(operator)
    except KeyError as exc:
        return _reject(operator, {}, str(exc))
    configuration = {
        "rows": rows,
        "cols": cols,
        "inner": inner,
        "density": density,
        "seed": seed,
        "dtype": dtype,
        "atol": atol,
        "rtol": rtol,
        "warmup": warmup,
        "samples": samples,
        "timeout_seconds": timeout_seconds,
        "memory_bytes": memory_bytes,
        "matrix_format": binding.matrix_format,
        "entry_point": binding.entry_point,
        "reference": {
            "csr": "scipy.sparse.csr_matrix multiplication",
            "vector": "numpy.dot",
            "layer-norm": "numpy mean and population variance, epsilon 1e-5",
            "reduction": "numpy.sum",
            "scan": "numpy.cumsum",
            "fft": "numpy.fft.fft",
            "fir": "numpy.convolve (mode='same')",
            "fd": "1D central finite difference",
        }.get(binding.matrix_format, "numpy.matmul"),
    }
    chosen_baseline = binding.baseline_source if baseline_source is None else baseline_source
    reason = _validate(configuration, chosen_baseline, candidate_source)
    if reason is not None:
        report = _reject(binding.name, configuration, reason)
        report.baseline_source_sha256 = _sha256_text(chosen_baseline) if chosen_baseline else None
        report.candidate_source_sha256 = _sha256_text(candidate_source) if candidate_source else None
        return report

    if binding.matrix_format == "layer-norm":
        rng = np.random.Generator(np.random.PCG64(seed))
        dtype_np = np.dtype(dtype)
        values = rng.standard_normal(rows).astype(dtype_np)
        epsilon = np.array(LAYER_NORM_EPS, dtype=dtype_np)
        matrices = [("Configured input", values, epsilon)]
    elif binding.matrix_format == "fir":
        rng = np.random.Generator(np.random.PCG64(seed))
        dtype_np = np.dtype(dtype)
        signal = rng.standard_normal(rows).astype(dtype_np)
        kernel = rng.standard_normal(min(9, max(3, rows))).astype(dtype_np)
        matrices = [("Configured input", signal, kernel)]
    elif binding.matrix_format == "fd":
        rng = np.random.Generator(np.random.PCG64(seed))
        dtype_np = np.dtype(dtype)
        values = rng.standard_normal(max(3, rows)).astype(dtype_np)
        matrices = [("Configured input", values, np.array(0, dtype=dtype_np))]
    elif binding.matrix_format in {"reduction", "scan", "fft"}:
        rng = np.random.Generator(np.random.PCG64(seed))
        dtype_np = np.dtype(dtype)
        values = rng.standard_normal(rows).astype(dtype_np)
        matrices = [("Configured input", values, np.array(0, dtype=dtype_np))]
    elif binding.matrix_format == "vector":
        rng = np.random.Generator(np.random.PCG64(seed))
        dtype_np = np.dtype(dtype)
        length = rows
        left_vector = rng.standard_normal(length).astype(dtype_np)
        right_vector = rng.standard_normal(length).astype(dtype_np)
        matrices = [("Configured input", left_vector, right_vector)]
    elif binding.matrix_format == "csr":
        matrices = build_sparse_cases(
            rows=rows,
            cols=cols,
            inner=inner,
            density=float(density),
            seed=seed,
            dtype_name=dtype,
            include_suite=include_suite,
        )
    else:
        left, right = build_dense_case(rows=rows, cols=cols, inner=inner, seed=seed, dtype_name=dtype)
        matrices = [("Configured dense input", left, right)]

    reports: list[CaseReport] = []
    with TemporaryDirectory(prefix="operatorlab-run-") as temporary:
        root = Path(temporary)
        if binding.matrix_format in {"vector", "layer-norm", "reduction", "scan", "fft", "fir", "fd"}:
            name, left, right = matrices[0]
            case_dir = root / "case-0"
            case_dir.mkdir()
            input_path = case_dir / "inputs.npz"
            np.savez(input_path, a=left, b=right)
            digest = hashlib.sha256(input_path.read_bytes()).hexdigest()
            reports.append(
                _run_case(
                    workdir=case_dir,
                    matrix_format=binding.matrix_format,
                    entry_point=binding.entry_point,
                    baseline_source=chosen_baseline,
                    candidate_source=candidate_source,
                    input_path=input_path,
                    input_sha256=digest,
                    case_name=name,
                    dtype_name=dtype,
                    atol=atol,
                    rtol=rtol,
                    warmup=warmup,
                    samples=samples,
                    timeout_seconds=timeout_seconds,
                    memory_bytes=memory_bytes,
                )
            )
        elif binding.matrix_format == "csr":
            for index, case in enumerate(matrices):
                case_dir = root / f"case-{index}"
                case_dir.mkdir()
                input_path = case_dir / "inputs.npz"
                digest = _write_sparse(input_path, case)
                reports.append(
                    _run_case(
                        workdir=case_dir,
                        matrix_format="csr",
                        entry_point=binding.entry_point,
                        baseline_source=chosen_baseline,
                        candidate_source=candidate_source,
                        input_path=input_path,
                        input_sha256=digest,
                        case_name=case.name,
                        dtype_name=case.dtype,
                        atol=atol,
                        rtol=rtol,
                        warmup=warmup,
                        samples=samples,
                        timeout_seconds=timeout_seconds,
                        memory_bytes=memory_bytes,
                    )
                )
        else:
            name, left, right = matrices[0]
            case_dir = root / "case-0"
            case_dir.mkdir()
            input_path = case_dir / "inputs.npz"
            np.savez(input_path, a=left, b=right)
            digest = hashlib.sha256(input_path.read_bytes()).hexdigest()
            reports.append(
                _run_case(
                    workdir=case_dir,
                    matrix_format="dense",
                    entry_point=binding.entry_point,
                    baseline_source=chosen_baseline,
                    candidate_source=candidate_source,
                    input_path=input_path,
                    input_sha256=digest,
                    case_name=name,
                    dtype_name=dtype,
                    atol=atol,
                    rtol=rtol,
                    warmup=warmup,
                    samples=samples,
                    timeout_seconds=timeout_seconds,
                    memory_bytes=memory_bytes,
                )
            )

    if any(case.execution_status != "succeeded" for case in reports):
        execution_status = "failed"
    else:
        execution_status = "succeeded"
    if reports and all(case.verification_status == "pass" for case in reports):
        verification_status = "pass"
    elif any(case.verification_status == "fail" for case in reports):
        verification_status = "fail"
    elif reports:
        verification_status = "error"
    else:
        verification_status = "not_run"
    headline = next((case for case in reports if case.name == "Configured input"), reports[0] if reports else None)
    abs_errors = [case.max_absolute_error for case in reports if case.max_absolute_error is not None]
    rel_errors = [case.max_relative_error for case in reports if case.max_relative_error is not None]
    mean_errors = [case.mean_absolute_error for case in reports if case.mean_absolute_error is not None]
    publish = execution_status == "succeeded" and verification_status == "pass" and headline is not None
    environment = _environment()
    if execution_status == "succeeded":
        environment["sandbox"] = sandbox_backend()
    else:
        environment["sandbox"] = "unconfirmed"
    observed = {} if headline is None else headline.resource_limits
    address_space = observed.get("RLIMIT_AS", "")
    address_space_enforced = address_space.isdigit() and int(address_space) <= int(configuration["memory_bytes"])
    # RLIMIT_AS is an address-space cap, not a per-job resident-memory cgroup.
    # Keep the stronger capability false until a delegated cgroup is created.
    environment["address_space_limit_enforced"] = address_space_enforced
    environment["memory_limit_enforced"] = False
    environment["address_space_limit"] = int(address_space) if address_space.isdigit() else None
    environment["memory_limit_error"] = "per_job_cgroup_unavailable"
    environment["cgroup_v2_per_job_enforcement_available"] = False
    cpu_limit = observed.get("RLIMIT_CPU", "")
    file_limit = observed.get("RLIMIT_FSIZE", "")
    environment["cpu_limit_seconds"] = int(cpu_limit) if cpu_limit.isdigit() else None
    environment["file_size_limit_bytes"] = int(file_limit) if file_limit.isdigit() else None
    return RunReport(
        run_id=str(uuid.uuid4()),
        operator=binding.name,
        execution_status=execution_status,
        verification_status=verification_status,
        configuration=configuration,
        cases=reports,
        max_absolute_error=max(abs_errors) if abs_errors else None,
        max_relative_error=max(rel_errors) if rel_errors else None,
        mean_absolute_error=(sum(mean_errors) / len(mean_errors)) if mean_errors else None,
        baseline_runtime=None if headline is None else headline.baseline,
        candidate_runtime=None if headline is None else headline.candidate,
        speedup=None if not publish or headline is None else headline.speedup,
        runtime_improvement_percent=None if not publish or headline is None else headline.runtime_improvement_percent,
        environment=environment,
        baseline_source_sha256=_sha256_text(chosen_baseline),
        candidate_source_sha256=_sha256_text(candidate_source),
    )


def run_operator(*args, **kwargs) -> RunReport:
    """Run through the local provider and translate unavailable isolation into a rejected report."""
    try:
        return _run_operator(*args, **kwargs)
    except SandboxUnavailable as exc:
        operator = args[0] if args else kwargs.get("operator", "unknown")
        report = _reject(operator, {}, exc.message + " " + str(exc.details.get("reason")))
        report.environment["sandbox_error_code"] = exc.code
        report.environment["sandbox_reason"] = exc.details.get("reason")
        report.environment["sandbox_probe_returncode"] = exc.details.get("probe_returncode")
        return report
