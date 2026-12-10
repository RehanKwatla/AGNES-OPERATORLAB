# Benchmark methodology

Sparse matrix runs compare two implementations on the same input, dtype, seed, and machine.

- The trusted reference is SciPy CSR matrix multiplication in its own worker. It is not timed as the candidate.
- The baseline is the stored baseline source. The candidate is the latest suggestion, or `A @ B` when no suggestion has been saved.
- Warmup calls are excluded from the sample list. Every recorded sample is kept, including outliers. The parent recomputes the median, mean, and standard deviation from that list.
- Timing uses `time.perf_counter` around the call. The device label is `cpu`.
- Resident set size comes from `ru_maxrss`. Python allocator peak comes from `tracemalloc`. Those numbers are stored separately and are not interchangeable.
- Speedup is `baseline_median / candidate_median`. It is stored and shown only when verification passed and the candidate median is positive.
- Runtime improvement percent is `(baseline_median - candidate_median) / baseline_median * 100`. It is withheld when the baseline median is not positive or verification failed.
- Memory reduction percent uses the same formula on peak resident set size, and is withheld on the same conditions.
- A faster candidate that fails `abs(candidate - reference) <= atol + rtol * abs(reference)` is not a successful optimization.
- Re-running a saved experiment uses the same seed, dimensions, density, tolerance, and stored sources. The new run records its own samples and environment.

The engine test suite also runs an extra pattern set (empty, identity, highly sparse, dtype, and magnitude cases). API runs execute the configured input so a request stays within the worker timeout. Set `OPERATORLAB_SUITE=true` on the worker to include the pattern set.
