"""Template rendered per role by runtime_dist. Requires a protected launcher."""
import sys

if not (sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode
        and sys.flags.ignore_environment and sys.flags.no_user_site
        and not sys.flags.inspect and sys.platform == "linux"):
    raise SystemExit("isolated Linux Python required")

import os

ROLE = None  # builder role
FILES = {}  # builder digests
ROOT = os.path.dirname(__file__)
VERSION = f"{sys.version_info.major}.{sys.version_info.minor}"
LIB = f"{sys.base_prefix}/{sys.platlibdir}"
STD = f"{LIB}/python{VERSION}"
DYN = STD + "/lib-dynload"
SITE = STD + "/site-packages"
ZIP = f"{LIB}/python{VERSION.replace('.', '')}.zip"


def require(ok):
    if not ok:
        raise SystemExit("runtime integrity check failed")


require(sys.implementation.name == "cpython" and os.getuid() == os.geteuid() != 0
        and os.getgid() == os.getegid())
require(ROLE and not sys.pycache_prefix and os.path.isabs(ROOT) and sys.prefix == sys.base_prefix
        and sys.path == [ZIP, STD, DYN] and not os.path.lexists(ZIP))
require(not any(k in sys.modules for k in ("site", "sitecustomize", "usercustomize")))
sys.path[:] = [STD, DYN]

import hashlib
from importlib import machinery, util
from pathlib import Path
import stat

BUILTIN = machinery.BuiltinImporter
FROZEN = machinery.FrozenImporter
require(sys.meta_path == [BUILTIN, FROZEN, machinery.PathFinder])
BASE = Path(ROOT)


def protected(path, directory=False):
    info = path.lstat()
    require(stat.S_ISDIR(info.st_mode) if directory else
            stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
    require(not os.access(path, os.W_OK) and not info.st_mode & 0o022)


def tree_root(path):
    protected(path, True)
    for parent in path.parents:
        if parent == Path("/tmp"):
            info = parent.lstat()
            require(stat.S_ISDIR(info.st_mode) and info.st_mode & stat.S_ISVTX)
        else:
            protected(parent, True)


def snapshot():
    tree_root(BASE)
    protected(BASE / "launch.py")
    remaining = set(FILES)
    dirs = {p for name in FILES for p in Path(name).parents}
    sources = {}

    def visit(folder):
        for item in folder.iterdir():
            if item == BASE / "launch.py":
                continue
            if item == BASE / ".job-private":
                require(ROLE in ("collector", "analyzer", "importer"))
                protected(item, True)
                protected(item / "components", True)
                slot = "collector" if ROLE == "collector" else "analyzer"
                storage = item / "components" / slot
                require(set(item.iterdir()) == {item / "components"})
                require(set(storage.parent.iterdir()) == {storage})
                info = storage.lstat()
                require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid()
                        and stat.S_IMODE(info.st_mode) == 0o700)
                continue
            relative = item.relative_to(BASE)
            if relative in dirs:
                protected(item, True)
                visit(item)
                continue
            name = relative.as_posix()
            require(name in remaining)
            remaining.remove(name)
            protected(item)
            raw = item.read_bytes()
            require(hashlib.sha256(raw).hexdigest() == FILES[name])
            if item.suffix == ".py":
                package = item.name == "__init__.py"
                module = relative.parent if package else relative.with_suffix("")
                sources[".".join(module.parts)] = (item, raw, package)

    visit(BASE)
    require(not remaining)
    return sources


class VerifiedSource(machinery.SourceFileLoader):
    """Compile the checked bytes directly. Never consult a bytecode cache."""
    def __init__(self, name, path, raw):
        super().__init__(name, str(path))
        self.raw = raw

    def get_code(self, fullname):
        return self.source_to_code(self.raw, self.path)


def trusted_origin(name, origin):
    path = Path(origin)
    require(path.is_absolute() and ".." not in path.parts)
    if path.is_relative_to(SITE):
        require(ROLE in ("issuer", "importer"))
        require((name.split(".")[0] == "cryptography" and path.is_relative_to(Path(SITE)/"cryptography"))
                or (name == "_cffi_backend" and path.parent == Path(SITE)
                    and path.name in {"_cffi_backend"+s for s in machinery.EXTENSION_SUFFIXES}))
    else:
        require(path.is_relative_to(STD) and name.split(".")[0] in sys.stdlib_module_names)
    protected(path)
    for parent in path.parents:
        if parent == Path(STD):
            break
        protected(parent, True)


class Origins:
    def __init__(self, sources):
        self.sources = sources

    def find_spec(self, fullname, path=None, target=None):
        require(sys.path == [STD, DYN])
        if not all(part.isidentifier() for part in fullname.split(".")):
            raise ModuleNotFoundError(fullname, name=fullname)
        if fullname in self.sources:
            file, raw, package = self.sources[fullname]
            loader = VerifiedSource(fullname, file, raw)
            return util.spec_from_file_location(fullname, file, loader=loader,
                                               submodule_search_locations=[] if package else None)
        top = fullname.split(".")[0]
        if top in ("cryptography", "_cffi_backend") and ROLE in ("issuer", "importer"):
            roots = [SITE]
        elif top in sys.stdlib_module_names:
            roots = [STD, DYN]
        else:
            raise ModuleNotFoundError(fullname, name=fullname)
        parts = fullname.split(".")[:-1]
        for root in roots:
            folder = Path(root).joinpath(*parts)
            if not folder.exists():
                continue
            tree_root(folder)
            finder = machinery.FileFinder(str(folder),
                (machinery.ExtensionFileLoader, machinery.EXTENSION_SUFFIXES),
                (machinery.SourceFileLoader, machinery.SOURCE_SUFFIXES))
            spec = finder.find_spec(fullname)
            if spec and spec.origin:
                trusted_origin(fullname, spec.origin)
                if isinstance(spec.loader, machinery.SourceFileLoader):
                    spec.loader = VerifiedSource(fullname, spec.origin, Path(spec.origin).read_bytes())
                return spec
        raise ModuleNotFoundError(fullname, name=fullname)


def activate():
    tree_root(Path(STD))
    tree_root(Path(DYN))
    for name, module in tuple(sys.modules.items()):
        if name == "__main__":
            continue
        require(name.split(".")[0] not in ("apps", "tools", "cryptography", "_cffi_backend"))
        spec = getattr(module, "__spec__", None)
        require(spec is not None)
        if spec.loader not in (BUILTIN, FROZEN):
            require(spec.origin and name.split(".")[0] in sys.stdlib_module_names)
            trusted_origin(name, spec.origin)
    sources = snapshot()
    sys.meta_path[:] = [BUILTIN, FROZEN, Origins(sources)]


def main():
    activate()
    if ROLE in ("collector", "analyzer"):
        storage = BASE / ".job-private" / "components" / ROLE
        require(storage.resolve(strict=True) == storage and storage.is_dir())
        import runpy
        runpy.run_module("apps." + ROLE, run_name="__main__")
    else:
        require(sys.argv[1:] == ["--check"])
        pass  # role check
        print(ROLE, "imports OK")


if __name__ == "__main__":
    main()
