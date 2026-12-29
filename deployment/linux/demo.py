"""Fail-closed synthetic entry point for the inactive Linux service templates."""
import os
from pathlib import Path
import re
import runpy
import stat
import sys

IDS = {"collector": 860, "analyzer": 861, "validator": 862}


def require(ok):
    if not ok:
        raise ValueError("unverified sandbox")


def mount_path(token):
    # Decode only the kernel's mountinfo path escapes, never normalize aliases.
    require(not re.search(r"\\(?!040|011|012|134)", token))
    decoded = re.sub(r"\\(040|011|012|134)", lambda m: chr(int(m[1], 8)), token)
    path = Path(decoded)
    require(path.anchor == "/" and str(path) == decoded and ".." not in path.parts)
    return path


def options(token):
    values = token.split(",")
    require(all(values) and len(values) == len(set(values)))
    require(all(re.fullmatch(r"[a-zA-Z0-9_.-]+(?:=.+)?", value) for value in values))
    flags = set(values)
    require(values[0] in ("ro", "rw") and len(flags & {"ro", "rw"}) == 1)
    return flags


def scratch_device(mounts, root, scratch):
    """Require one unambiguous private mount tree, including non-app paths."""
    require(isinstance(mounts, str) and mounts.endswith("\n"))
    paths, ids, devices = {}, set(), {}
    for line in mounts[:-1].split("\n"):
        parts = line.split(" ")
        # Exactly six fields before the separator. Reject shared, slave,
        # propagation-from, unbindable and unknown optional metadata.
        require(len(parts) == 10 and parts[6] == "-" and all(parts))
        require(all(c.isprintable() for c in line))
        mid, parent, dev, origin, target, flags, _, kind, source, superopts = parts
        require(all(re.fullmatch(r"[1-9][0-9]{0,9}", n) for n in (mid, parent)))
        require(max(int(mid), int(parent)) <= 2**31 - 1)
        require(mid not in ids and re.fullmatch(r"(0|[1-9][0-9]*):(0|[1-9][0-9]*)", dev))
        major, minor = map(int, dev.split(":"))
        require(major < 4096 and minor < 2**20 and (major or minor))
        path = mount_path(target)
        require(path not in paths)
        ids.add(mid)
        require(devices.setdefault(dev, kind) == kind)
        paths[path] = (mid, parent, dev, mount_path(origin), options(flags),
                       kind, source, options(superopts))

    top = Path("/")
    require(top in paths and root in paths and scratch in paths)
    for path, (mid, parent, *_) in paths.items():
        if path == top:
            require(parent == mid or parent not in ids)
        else:
            ancestor = next(p for p in path.parents if p in paths)
            require(parent == paths[ancestor][0])
    require("ro" in paths[root][4])
    require({p for p in paths if root in p.parents} == {scratch})
    _, _, dev, origin, flags, kind, source, superopts = paths[scratch]
    require(kind == "tmpfs" and source == "tmpfs" and origin == top)
    require(dev.startswith("0:") and sum(row[2] == dev for row in paths.values()) == 1)
    require({"rw", "nodev", "nosuid", "noexec"} <= flags and "rw" in superopts)
    require(flags <= {"rw", "nodev", "nosuid", "noexec", "relatime", "noatime",
                      "nodiratime", "strictatime", "nosymfollow"})
    return tuple(map(int, dev.split(":")))


def check_device(info, expected):
    require((os.major(info.st_dev), os.minor(info.st_dev)) == expected)


def verify(role, uid, gid, groups, label, status, mounts):
    expected = IDS[role]
    require(uid == gid == expected and set(groups) <= {expected})
    require(label.strip() == f"career-{role} (enforce)")
    fields = dict(line.split(":", 1) for line in status.splitlines() if ":" in line)
    require(fields["NoNewPrivs"].strip() == "1" and fields["Seccomp"].strip() == "2")
    for key in ("CapEff", "CapPrm", "CapBnd", "CapAmb", "CapInh"):
        require(int(fields[key], 16) == 0)
    root = Path("/opt/career-app") / role
    scratch = root / ".job-private/components" / role
    return root, scratch, scratch_device(mounts, root, scratch)


def recheck(inventory, current, before, after):
    # Compare every mount record, including IDs, parentage and source roots.
    require(current == inventory and os.path.samestat(before, after))


def main():
    require(len(sys.argv) == 2 and sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode)
    role = sys.argv[1]
    proc = Path("/proc/self")
    inventory = (proc / "mountinfo").read_bytes()
    root, scratch, device = verify(
        role, os.getuid(), os.getgid(), os.getgroups(),
        (proc / "attr/current").read_text(), (proc / "status").read_text(),
        inventory.decode("utf-8"))
    for directory in scratch.parents:
        info = directory.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022)
    info = scratch.lstat()
    check_device(info, device)
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == IDS[role] and
            stat.S_IMODE(info.st_mode) == 0o700 and not any(scratch.iterdir()))
    fs = os.statvfs(scratch)
    require(0 < fs.f_blocks * fs.f_frsize <= 32 * 1024**2)
    require(Path(__file__) == root / "demo.py")
    recheck(inventory, (proc / "mountinfo").read_bytes(), info, scratch.lstat())
    sys.path.insert(0, str(root))
    if role == "validator":
        from apps.gateway.validator import normalize
        from apps.transfer.contracts import LIMIT
        with (root / "config/validator.json").open("rb") as stream:
            raw = stream.read(LIMIT + 1)
        require(len(raw) <= LIMIT and raw.endswith(b"\n") and normalize(raw[:-1]) == raw[:-1])
    else:
        sys.argv = ["demo", "--offline" if role == "collector" else "--demo"]
        runpy.run_module("apps." + role, run_name="__main__")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        raise SystemExit("Synthetic check blocked") from None
