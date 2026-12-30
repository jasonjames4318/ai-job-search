"""Offline inspection of an inert dependency staging tree. Never imports it."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

ROLES = ("collector", "analyzer", "validator", "issuer", "importer")
POLICY = {
    "schema": "offline-role-dependencies.v1",
    "platform": "debian13-x86_64-cpython-312",
    "versions": {
        "cpython": "3.12.14", "libc6": "2.41-12+deb13u4", "libgcc-s1": "14.2.0-19",
        "openssl-python": "3.5.8", "sqlite": "3.53.1", "cryptography": "50.0.0",
        "openssl-cryptography": "4.0.1", "cffi": "2.1.1", "pycparser": "3.0",
    },
    "native_needed": {
        "python3.12": ["libpthread.so.0", "libdl.so.2", "libutil.so.1", "libm.so.6",
                       "librt.so.1", "libc.so.6"],
        "ld-linux-x86-64.so.2": [],
        "libc.so.6": ["ld-linux-x86-64.so.2"],
        "libdl.so.2": ["libc.so.6"],
        "libm.so.6": ["libc.so.6", "ld-linux-x86-64.so.2"],
        "libpthread.so.0": ["libc.so.6"],
        "librt.so.1": ["libc.so.6"],
        "libutil.so.1": ["libc.so.6"],
        "_cffi_backend.cpython-312-x86_64-linux-gnu.so": [
            "libpthread.so.0", "libc.so.6", "ld-linux-x86-64.so.2"],
        "_rust.abi3.so": ["libgcc_s.so.1", "libc.so.6", "ld-linux-x86-64.so.2"],
        "libgcc_s.so.1": ["libc.so.6", "ld-linux-x86-64.so.2"],
    },
    "requires": {"cryptography": ["cffi"], "cffi": ["pycparser"], "pycparser": []},
    "roles": {r: ["common", r] + (["crypto"] if r in ("issuer", "importer") else [])
              for r in ROLES},
}
# Shape only, including exact role-specific paths. No artifact trust derives from this.
LAYOUT = "189f0ed011134389a7d15e80a385f04ba68b424503f6147510a720e9550654a6"
HEX = re.compile("[0-9a-f]{64}")


def require(condition):
    if not condition:
        raise ValueError("dependency policy mismatch")


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs))
    return result


def directory(path):
    require(path.is_absolute() and ".." not in path.parts and path.anchor == "/")
    for item in (*reversed(path.parents), path):
        require(stat.S_ISDIR(item.lstat().st_mode))


def read(path, limit):
    """Bounded, single-open read. Staging and its ancestors must remain sealed."""
    before = path.lstat()
    require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and before.st_size <= limit)
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        opened = os.fstat(stream.fileno())
        require(os.path.samestat(before, opened) and stat.S_ISREG(opened.st_mode))
        raw = stream.read(before.st_size + 1)
        after = os.fstat(stream.fileno())
    require(len(raw) == before.st_size and after.st_nlink == 1
            and before.st_ctime_ns == after.st_ctime_ns and os.path.samestat(after, path.lstat()))
    return raw


def _inventory(role, manifest, inventory_sha256):
    # The caller controls this checksum. It can only detect inconsistent inputs.
    require(role in ROLES and isinstance(inventory_sha256, str) and HEX.fullmatch(inventory_sha256))
    directory(manifest.parent)
    raw = read(manifest, 256 * 1024)
    require(hashlib.sha256(raw).hexdigest() == inventory_sha256)
    doc = json.loads(raw.decode("utf8"), object_pairs_hook=unique)
    require(isinstance(doc, dict) and doc.pop("status", None) == "observed")
    files = doc.pop("files", None)
    require(doc == POLICY and isinstance(files, dict))
    layout = {}
    for group, entries in files.items():
        require(isinstance(entries, dict) and entries)
        require(all(isinstance(value, str) and HEX.fullmatch(value) for value in entries.values()))
        layout[group] = sorted(entries)
    require(hashlib.sha256(json.dumps(layout, sort_keys=True).encode()).hexdigest() == LAYOUT)
    expected = {}
    for group in POLICY["roles"][role]:
        require(expected.keys().isdisjoint(files[group]))
        expected.update(files[group])
    return expected


def observe(role, manifest, inventory_sha256, root) -> None:
    """Raise for inconsistent inputs. Never return an authorization decision."""
    expected = _inventory(role, manifest, inventory_sha256)
    directory(root)
    parents = {p for name in expected for p in Path(name).parents}
    device = root.stat().st_dev

    def visit(folder):
        for path in folder.iterdir():
            info = path.lstat()
            require(info.st_dev == device)
            relative = path.relative_to(root)
            if stat.S_ISDIR(info.st_mode):
                require(relative in parents)
                visit(path)
            else:
                digest = expected.pop(relative.as_posix(), None)
                require(digest is not None and stat.S_ISREG(info.st_mode))
                require(hashlib.sha256(read(path, 64 * 1024 * 1024)).hexdigest() == digest)

    visit(root)
    require(not expected)


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False, add_help=False,
                                     description="Observation only. Production authorization unavailable.")
    parser.add_argument("action", choices=("observe",))
    parser.add_argument("role", choices=ROLES)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("inventory_sha256")
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    try:
        require(sys.platform == "linux" and sys.flags.isolated and sys.flags.no_site
                and sys.flags.dont_write_bytecode)
        observe(args.role, args.manifest, args.inventory_sha256, args.root)
    except (OSError, ValueError, RecursionError, OverflowError):
        integrity = "rejected"
    else:
        integrity = "match"
    # No CLI outcome may satisfy a success-based deployment gate.
    print(json.dumps({"integrity": integrity, "independent_authenticity": "unverified",
                      "production_authorized": False, "authority": "unavailable"}))
    raise SystemExit(3 if integrity == "match" else 1)


if __name__ == "__main__":
    main()
