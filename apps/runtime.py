"""Common local demo plumbing. No discovery, network or AI dependencies."""
import argparse
import json
from pathlib import Path
import stat
import tempfile

ROOT = Path(__file__).absolute().parents[1]


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def checked(path):
    """Reject links, Windows reparse points and multiply linked input files."""
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError("absolute normalized path required")
    for item in (*reversed(path.parents), path):
        try:
            info = item.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("linked path")
        if not stat.S_ISDIR(info.st_mode):
            if item != path or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ValueError("unsafe file")
    return path


def read_config(path):
    with checked(path).open("rb") as stream:
        raw = stream.read(65537)
    if len(raw) > 65536:
        raise ValueError("oversized configuration")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique)


def storage(role, name):
    # The configuration selects its own reserved slot, never a path.
    if role not in ("collector", "analyzer") or name != role:
        raise ValueError("wrong storage slot")
    return checked(ROOT / ".job-private" / "components" / role)


def run(role, flag, operation):
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument(flag, required=True, action="store_true", help="Run the bundled synthetic fixture")
    parser.parse_args()
    try:
        config = read_config(ROOT / "config" / (role + ".json"))
        if not isinstance(config, dict) or set(config) != {"schema", "storage", "fixture"} | (
                {"as_of"} if role == "collector" else set()):
            raise ValueError("unexpected configuration")
        if config["schema"] != role + ".demo.v1":
            raise ValueError("unsupported schema")
        base = storage(role, config["storage"])
        base.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=base) as tmp:
            result = operation(config, Path(tmp))
        print(json.dumps(result, sort_keys=True, allow_nan=False))
    except (ValueError, TypeError, KeyError, OSError, RecursionError):
        parser.error("invalid demo input or unsafe storage; no fallback")
