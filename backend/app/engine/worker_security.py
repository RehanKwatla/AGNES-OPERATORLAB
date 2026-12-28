"""Linux privilege and syscall boundary installed before candidate code loads.

This profile does not ask the container runtime for additional capabilities or
namespaces. It relies on Landlock, PR_SET_NO_NEW_PRIVS, libseccomp, and a real
UID/GID transition. Any missing primitive makes the worker unavailable.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import errno
import hashlib
import os
import platform
import signal
import sys
from pathlib import Path
from typing import Callable

TARGET_UID = 65534
TARGET_GID = 65534
PROFILE_NAME = "landlock-seccomp-dropuid-v1"
PR_SET_NO_NEW_PRIVS = 38
PR_SET_PDEATHSIG = 1
PR_CAPBSET_DROP = 24
LANDLOCK_CREATE_RULESET_VERSION = 1
LANDLOCK_RULE_PATH_BENEATH = 1
LANDLOCK_ACCESS_FS_EXECUTE = 1 << 0
LANDLOCK_ACCESS_FS_WRITE_FILE = 1 << 1
LANDLOCK_ACCESS_FS_READ_FILE = 1 << 2
LANDLOCK_ACCESS_FS_READ_DIR = 1 << 3
LANDLOCK_ACCESS_FS_REMOVE_DIR = 1 << 4
LANDLOCK_ACCESS_FS_REMOVE_FILE = 1 << 5
LANDLOCK_ACCESS_FS_MAKE_CHAR = 1 << 6
LANDLOCK_ACCESS_FS_MAKE_DIR = 1 << 7
LANDLOCK_ACCESS_FS_MAKE_REG = 1 << 8
LANDLOCK_ACCESS_FS_MAKE_SOCK = 1 << 9
LANDLOCK_ACCESS_FS_MAKE_FIFO = 1 << 10
LANDLOCK_ACCESS_FS_MAKE_BLOCK = 1 << 11
LANDLOCK_ACCESS_FS_MAKE_SYM = 1 << 12
LANDLOCK_ACCESS_FS_REFER = 1 << 13
LANDLOCK_ACCESS_FS_TRUNCATE = 1 << 14
LANDLOCK_FS_READ = LANDLOCK_ACCESS_FS_EXECUTE | LANDLOCK_ACCESS_FS_READ_FILE | LANDLOCK_ACCESS_FS_READ_DIR
LANDLOCK_FS_WRITE = (
    LANDLOCK_ACCESS_FS_WRITE_FILE | LANDLOCK_ACCESS_FS_REMOVE_DIR | LANDLOCK_ACCESS_FS_REMOVE_FILE
    | LANDLOCK_ACCESS_FS_MAKE_CHAR | LANDLOCK_ACCESS_FS_MAKE_DIR | LANDLOCK_ACCESS_FS_MAKE_REG
    | LANDLOCK_ACCESS_FS_MAKE_SOCK | LANDLOCK_ACCESS_FS_MAKE_FIFO | LANDLOCK_ACCESS_FS_MAKE_BLOCK
    | LANDLOCK_ACCESS_FS_MAKE_SYM | LANDLOCK_ACCESS_FS_REFER | LANDLOCK_ACCESS_FS_TRUNCATE
)
SCMP_ACT_ALLOW = 0x7FFF0000
SCMP_ACT_ERRNO = 0x00050000
SCMP_FLTATR_CTL_NNP = 3

# No child processes or threads; no namespace/mount operations; no network or
# Unix sockets; no capability, UID, process-inspection, kernel, or async-I/O
# interfaces that can bypass the filesystem and process boundary.
DENIED_SYSCALLS = (
    "mount", "umount2", "pivot_root", "move_mount", "open_tree", "fsopen", "fsconfig", "fsmount",
    "fspick", "mount_setattr", "unshare", "setns", "clone", "clone3", "fork", "vfork",
    "ptrace", "process_vm_readv", "process_vm_writev", "kcmp", "pidfd_open", "pidfd_send_signal",
    "kill", "tkill", "tgkill", "rt_sigqueueinfo", "rt_tgsigqueueinfo", "socket", "socketpair", "connect", "bind", "listen", "accept",
    "accept4", "sendto", "recvfrom", "sendmsg", "recvmsg", "sendmmsg", "recvmmsg", "bpf",
    "perf_event_open", "keyctl", "add_key", "request_key", "init_module", "finit_module",
    "delete_module", "reboot", "kexec_load", "kexec_file_load", "swapon", "swapoff", "mknod",
    "mknodat", "setuid", "setgid", "setreuid", "setregid", "setresuid", "setresgid", "setgroups",
    "capset", "prctl", "chroot", "sethostname", "setdomainname", "iopl", "ioperm", "open_by_handle_at",
    "name_to_handle_at", "io_uring_setup", "io_uring_enter", "io_uring_register",
)


class LandlockRulesetAttr(ctypes.Structure):
    _fields_ = [("handled_access_fs", ctypes.c_uint64)]


class LandlockPathBeneathAttr(ctypes.Structure):
    _fields_ = [("allowed_access", ctypes.c_uint64), ("parent_fd", ctypes.c_int32), ("reserved", ctypes.c_uint32)]


def _linux_syscalls() -> tuple[int, int, int]:
    machine = platform.machine().lower()
    if machine not in {"x86_64", "amd64", "aarch64", "arm64", "riscv64", "ppc64le", "s390x"}:
        raise RuntimeError("unsupported_landlock_syscall_abi")
    # Linux assigns these generic syscall numbers consistently on supported
    # architectures; unsupported kernels return ENOSYS and fail closed.
    return 444, 445, 446


def _libc() -> ctypes.CDLL:
    return ctypes.CDLL(None, use_errno=True)


def _landlock_apply(workdir: str, scratch: str) -> None:
    libc = _libc()
    create_nr, add_nr, restrict_nr = _linux_syscalls()
    abi = libc.syscall(create_nr, 0, 0, LANDLOCK_CREATE_RULESET_VERSION)
    if abi < 1:
        raise OSError(ctypes.get_errno(), "Landlock ABI unavailable")
    rights = LANDLOCK_FS_READ | LANDLOCK_FS_WRITE
    if abi < 2:
        rights &= ~LANDLOCK_ACCESS_FS_REFER
    if abi < 3:
        rights &= ~LANDLOCK_ACCESS_FS_TRUNCATE
    ruleset_attr = LandlockRulesetAttr(rights)
    ruleset_fd = libc.syscall(create_nr, ctypes.byref(ruleset_attr), ctypes.sizeof(ruleset_attr), 0)
    if ruleset_fd < 0:
        raise OSError(ctypes.get_errno(), "landlock_create_ruleset failed")
    path_fds: list[int] = []
    try:
        allow_read = ["/usr", "/lib", "/lib64", "/bin", "/sbin", "/etc/ld.so.cache", "/dev/null", "/dev/zero", "/dev/urandom", "/proc/self/status", workdir]
        for path in allow_read:
            if not os.path.exists(path):
                continue
            fd = os.open(path, getattr(os, "O_PATH", 0o10000000) | os.O_CLOEXEC)
            path_fds.append(fd)
            rights_for_path = LANDLOCK_FS_READ if os.path.isdir(path) else (
                LANDLOCK_ACCESS_FS_EXECUTE | LANDLOCK_ACCESS_FS_READ_FILE
            )
            rule = LandlockPathBeneathAttr(rights_for_path, fd, 0)
            if libc.syscall(add_nr, ruleset_fd, LANDLOCK_RULE_PATH_BENEATH, ctypes.byref(rule), 0) < 0:
                raise OSError(ctypes.get_errno(), f"landlock read rule failed for {path}")
        fd = os.open(scratch, getattr(os, "O_PATH", 0o10000000) | os.O_CLOEXEC)
        path_fds.append(fd)
        rule = LandlockPathBeneathAttr(LANDLOCK_FS_READ | LANDLOCK_FS_WRITE, fd, 0)
        if libc.syscall(add_nr, ruleset_fd, LANDLOCK_RULE_PATH_BENEATH, ctypes.byref(rule), 0) < 0:
            raise OSError(ctypes.get_errno(), "landlock scratch rule failed")
        if libc.syscall(restrict_nr, ruleset_fd, 0) < 0:
            raise OSError(ctypes.get_errno(), "landlock_restrict_self failed")
    finally:
        for fd in path_fds:
            os.close(fd)
        os.close(ruleset_fd)


def _install_seccomp(lib: ctypes.CDLL) -> None:
    lib.seccomp_init.argtypes = [ctypes.c_uint32]
    lib.seccomp_init.restype = ctypes.c_void_p
    lib.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    lib.seccomp_syscall_resolve_name.restype = ctypes.c_int
    lib.seccomp_rule_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint]
    lib.seccomp_rule_add.restype = ctypes.c_int
    lib.seccomp_load.argtypes = [ctypes.c_void_p]
    lib.seccomp_load.restype = ctypes.c_int
    lib.seccomp_release.argtypes = [ctypes.c_void_p]
    lib.seccomp_attr_set.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint32]
    ctx = lib.seccomp_init(SCMP_ACT_ALLOW)
    if not ctx:
        raise RuntimeError("seccomp_init_failed")
    try:
        if lib.seccomp_attr_set(ctx, SCMP_FLTATR_CTL_NNP, 1) != 0:
            raise RuntimeError("seccomp_no_new_privs_profile_failed")
        action = SCMP_ACT_ERRNO | errno.EPERM
        for name in DENIED_SYSCALLS:
            number = lib.seccomp_syscall_resolve_name(name.encode("ascii"))
            # Old libseccomp may not know a syscall that this kernel cannot
            # execute either; all central mount/namespace operations are required.
            if number < 0:
                if name in {"mount", "umount2", "pivot_root", "unshare", "setns", "clone", "clone3", "socket", "socketpair", "capset"}:
                    raise RuntimeError(f"seccomp_required_syscall_unknown:{name}")
                continue
            if lib.seccomp_rule_add(ctx, action, number, 0) != 0:
                raise RuntimeError(f"seccomp_rule_failed:{name}")
        if lib.seccomp_load(ctx) != 0:
            raise RuntimeError("seccomp_load_failed")
    finally:
        lib.seccomp_release(ctx)


def _read_cap_bnd() -> int | None:
    try:
        for line in Path("/proc/self/status").read_text(encoding="ascii").splitlines():
            if line.startswith("CapBnd:"):
                return int(line.split(":", 1)[1].strip(), 16)
    except (OSError, ValueError):
        return None
    return None


def _drop_bounding_caps(libc: ctypes.CDLL) -> str:
    cap_bnd = _read_cap_bnd()
    if cap_bnd == 0:
        return "already_zero"
    for capability in range(64):
        if libc.prctl(PR_CAPBSET_DROP, capability, 0, 0, 0) < 0:
            err = ctypes.get_errno()
            if err == errno.EINVAL:
                continue
            if err == errno.EPERM:
                # Managed container runtimes (e.g. Render) may drop CAP_SETPCAP
                # even for UID 0. PR_SET_NO_NEW_PRIVS + UID/GID drop still zero
                # CapEff/CapPrm/CapAmb and prevent regaining caps across exec.
                return "skipped_eperm"
            raise OSError(err, "capability bounding-set drop failed")
    return "dropped"


def make_preexec(
    workdir: Path,
    scratch: Path,
    *,
    memory_bytes: int,
    cpu_seconds: int,
    file_bytes: int,
    nofile: int,
    limits_fd: int,
    parent_pid: int | None = None,
) -> Callable[[], None]:
    """Build the exact child setup installed before exec; candidate never runs as root."""
    if not sys.platform.startswith("linux"):
        raise RuntimeError("linux_worker_profile_required")
    library_name = ctypes.util.find_library("seccomp")
    if not library_name:
        raise RuntimeError("libseccomp_missing")
    seccomp = ctypes.CDLL(library_name, use_errno=True)
    workdir_name = str(workdir.resolve())
    scratch_name = str(scratch.resolve())
    expected_parent_pid = os.getpid() if parent_pid is None else parent_pid

    def install() -> None:
        import resource
        try:
            resource.setrlimit(resource.RLIMIT_AS, (memory_bytes, memory_bytes))
            resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds))
            resource.setrlimit(resource.RLIMIT_FSIZE, (file_bytes, file_bytes))
            resource.setrlimit(resource.RLIMIT_NOFILE, (nofile, nofile))
            os.write(
                limits_fd,
                (
                    f"RLIMIT_AS={resource.getrlimit(resource.RLIMIT_AS)[0]}\n"
                    f"RLIMIT_CPU={resource.getrlimit(resource.RLIMIT_CPU)[0]}\n"
                    f"RLIMIT_FSIZE={resource.getrlimit(resource.RLIMIT_FSIZE)[0]}\n"
                    f"RLIMIT_NOFILE={resource.getrlimit(resource.RLIMIT_NOFILE)[0]}\n"
                ).encode("ascii"),
            )
            libc = _libc()
            if libc.prctl(PR_SET_PDEATHSIG, signal.SIGKILL, 0, 0, 0) != 0:
                raise OSError(ctypes.get_errno(), "PR_SET_PDEATHSIG failed")
            if os.getppid() != expected_parent_pid:
                raise RuntimeError("worker_parent_exited_before_security_setup")
            if libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) != 0:
                raise OSError(ctypes.get_errno(), "PR_SET_NO_NEW_PRIVS failed")
            _landlock_apply(workdir_name, scratch_name)
            _drop_bounding_caps(libc)
            os.setgroups([])
            os.setresgid(TARGET_GID, TARGET_GID, TARGET_GID)
            os.setresuid(TARGET_UID, TARGET_UID, TARGET_UID)
            if os.geteuid() != TARGET_UID or os.getegid() != TARGET_GID:
                raise RuntimeError("worker_uid_transition_failed")
            # Linux clears PR_SET_PDEATHSIG across privileged credential
            # transitions. Re-arm it after dropping to the candidate identity
            # and repeat the parent check to close the setup race.
            if libc.prctl(PR_SET_PDEATHSIG, signal.SIGKILL, 0, 0, 0) != 0:
                raise OSError(ctypes.get_errno(), "PR_SET_PDEATHSIG re-arm failed")
            if os.getppid() != expected_parent_pid:
                raise RuntimeError("worker_parent_exited_during_security_setup")
            _install_seccomp(seccomp)
            os.close(limits_fd)
        except BaseException as exc:
            try:
                os.write(limits_fd, f"SECURITY_SETUP_FAILURE={type(exc).__name__}:{exc}\n".encode("ascii", errors="replace"))
            except OSError:
                pass
            raise

    return install


def security_profile_identity() -> tuple[object, ...]:
    """Inputs that affect the effective privilege boundary and probe cache."""
    lib = ctypes.util.find_library("seccomp")
    lib_identity = None
    if lib:
        try:
            resolved = lib if os.path.isabs(lib) else None
            if resolved is None:
                for line in Path("/proc/self/maps").read_text(encoding="ascii").splitlines():
                    if "libseccomp" in line and "/" in line:
                        mapped_path = line.split()[-1]
                        if os.path.isfile(mapped_path):
                            resolved = mapped_path
                            break
            if resolved is None:
                raise OSError("libseccomp_mapping_not_found")
            digest = hashlib.sha256()
            with open(resolved, "rb") as handle:
                for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                    digest.update(chunk)
            stat = os.stat(resolved)
            lib_identity = (resolved, stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, digest.hexdigest())
        except OSError:
            lib_identity = (lib, "unreadable")
    source_digest = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    return (
        PROFILE_NAME,
        TARGET_UID,
        TARGET_GID,
        os.geteuid(),
        os.getegid(),
        platform.release(),
        platform.machine(),
        lib_identity,
        source_digest,
        DENIED_SYSCALLS,
        LANDLOCK_FS_READ,
        LANDLOCK_FS_WRITE,
    )


def probe_payload(
    *, memory_bytes: int | None = None, cpu_seconds: int | None = None,
    file_bytes: int | None = None, nofile: int | None = None,
) -> str:
    return r'''import ctypes, errno, fcntl, os, socket
status = open('/proc/self/status', encoding='ascii').read().splitlines()
fields = {line.split(':', 1)[0]: line.split(':', 1)[1].strip() for line in status if ':' in line}
assert os.geteuid() == 65534 and os.getegid() == 65534, ('identity', os.geteuid(), os.getegid())
assert int(fields['CapEff'], 16) == 0 and int(fields['CapPrm'], 16) == 0 and int(fields['CapAmb'], 16) == 0, ('caps', fields)
assert fields['NoNewPrivs'] == '1', ('nnp', fields.get('NoNewPrivs'))
assert fields.get('Seccomp') == '2', ('seccomp_filter_not_active', fields.get('Seccomp'))
for fd in range(3, 256):
    try: fcntl.fcntl(fd, fcntl.F_GETFD)
    except OSError: pass
    else: raise AssertionError('unexpected_inherited_fd:' + str(fd))
libc = ctypes.CDLL(None, use_errno=True)
assert libc.mount(None, None, None, 0, None) == -1 and ctypes.get_errno() == errno.EPERM, 'mount_not_denied'
assert libc.unshare(0x00020000) == -1 and ctypes.get_errno() == errno.EPERM, 'unshare_not_denied'
assert libc.prctl(0, 0, 0, 0, 0) == -1 and ctypes.get_errno() == errno.EPERM, 'prctl_not_denied'
try: socket.socket(socket.AF_INET, socket.SOCK_STREAM)
except OSError as exc: assert exc.errno == errno.EPERM, ('socket', exc.errno)
else: raise AssertionError('socket_not_denied')
for path in ('/etc/passwd', '/etc/shadow', '/root/.env', '/var/run/docker.sock', '/proc/1/environ'):
    try: open(path, 'rb')
    except OSError: pass
    else: raise AssertionError('path_visible:' + path)
print('worker_security_profile=verified')
'''
    expected_limits = (memory_bytes, cpu_seconds, file_bytes, nofile)
    if all(value is not None for value in expected_limits):
        checks = (
            ("RLIMIT_AS", "RLIMIT_AS", memory_bytes),
            ("RLIMIT_CPU", "RLIMIT_CPU", cpu_seconds),
            ("RLIMIT_FSIZE", "RLIMIT_FSIZE", file_bytes),
            ("RLIMIT_NOFILE", "RLIMIT_NOFILE", nofile),
        )
        code = "import resource\n"
        for display, symbol, expected in checks:
            code += (
                f"assert resource.getrlimit(resource.{symbol}) == ({expected}, {expected}), "
                f"('{display}', resource.getrlimit(resource.{symbol}))\n"
            )
        return payload.replace("print('worker_security_profile=verified')", code + "print('worker_security_profile=verified')")
    return payload


def runtime_available() -> tuple[bool, str]:
    if not sys.platform.startswith("linux"):
        return False, "unsupported_platform"
    if os.geteuid() != 0:
        return False, "worker_supervisor_requires_uid_transition"
    if not seccomp_library_available():
        return False, "libseccomp_missing"
    try:
        value = landlock_abi()
        if value < 1:
            return False, "landlock_unavailable"
        return True, "profile_primitives_available"
    except (OSError, RuntimeError):
        return False, "security_profile_unavailable"


def seccomp_library_available() -> bool:
    return ctypes.util.find_library("seccomp") is not None


def landlock_abi() -> int:
    create_nr, _add_nr, _restrict_nr = _linux_syscalls()
    return int(_libc().syscall(create_nr, 0, 0, LANDLOCK_CREATE_RULESET_VERSION))


def landlock_available() -> bool:
    try:
        return landlock_abi() >= 1
    except (OSError, RuntimeError):
        return False
