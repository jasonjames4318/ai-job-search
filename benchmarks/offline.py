"""Linux only. Run from a trusted checkout with python3 -I -S -B benchmarks/offline.py."""
import ctypes
import errno
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
SIZES = (100, 1000, 10000)
STAGES = ("collect", "export", "validate", "seal", "import")
CLOCK = time.perf_counter


def require(ok):
    if not ok:
        raise ValueError("benchmark invariant failed")


def offline():
    # One-way restriction on this process and descendants only. No firewall changes.
    lib = ctypes.CDLL("libseccomp.so.2")
    ptr, integer = ctypes.c_void_p, ctypes.c_int
    lib.seccomp_init.argtypes = [ctypes.c_uint32]
    lib.seccomp_init.restype = ptr
    lib.seccomp_rule_add.argtypes = [ptr, ctypes.c_uint32, integer, ctypes.c_uint]
    lib.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    lib.seccomp_load.argtypes = lib.seccomp_release.argtypes = [ptr]
    ctx = lib.seccomp_init(0x7fff0000)  # SCMP_ACT_ALLOW
    require(ctx)
    try:
        for name in (b"socket", b"socketpair", b"connect", b"sendto", b"sendmsg",
                     b"sendmmsg", b"bind", b"listen", b"accept", b"accept4", b"io_uring_setup"):
            number = lib.seccomp_syscall_resolve_name(name)
            require(number >= 0)
            require(lib.seccomp_rule_add(ctx, 0x50000 | errno.EPERM, number, 0) == 0)
        require(lib.seccomp_load(ctx) == 0)
    finally:
        lib.seccomp_release(ctx)


def worker(stage, count, root):
    require(stage in (*STAGES, "prepare", "analyzer") and count in SIZES)
    proc = subprocess.run([sys.executable, "-I", "-S", "-B", str(ROOT / "benchmarks/worker.py"),
                           stage, str(count), str(CLOCK())], cwd=root, env={"TMPDIR": str(root)},
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          text=True, check=True, timeout=600)
    return json.loads(proc.stdout)


def stats(values):
    return {"median": statistics.median(values), "max": max(values),
            "sd": statistics.stdev(values)}


def summarize(samples):
    return {key: stats([row[key] for row in samples]) for key in samples[0]}


def run():
    require(sys.platform == "linux" and sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode)
    os.umask(0o077)
    offline()
    sys.path.insert(0, str(ROOT))
    from apps.runtime import checked
    base = checked(ROOT / ".job-private/tmp")
    base.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(base.stat().st_uid == os.getuid() and base.stat().st_mode & 0o077 == 0)
    results = {}
    for count in (0, *SIZES):
        samples = []
        for iteration in range(5):
            with tempfile.TemporaryDirectory(dir=base) as tmp:
                folder = Path(tmp)
                if count:
                    worker("prepare", count, folder)
                row = {s: worker(s, count or 100, folder) for s in (STAGES if count else ("analyzer",))}
                samples.append(row)
                print(count, iteration + 1, {k: round(v["wall_s"], 3) for k,v in row.items()},
                      file=sys.stderr, flush=True)
        results[count or "profile"] = {
            "samples": samples,
            "summary": {s: summarize([r[s] for r in samples]) for s in samples[0]}}
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    run()
