"""Development-only builder for pristine, offline R2a.2 role directories."""
import argparse
import hashlib
import os
from pathlib import Path
import stat

ROOT = Path(__file__).resolve().parents[1]
COMMON = ("launch.py", "LICENSE", "apps/__init__.py", "apps/runtime.py")
CONTRACT = ("apps/transfer/__init__.py", "apps/transfer/contracts.py")
ROLES = {
    "collector": COMMON + CONTRACT + (
        "apps/collector/adapters.py", "apps/collector/discovery.py",
        "apps/collector/__init__.py", "apps/collector/__main__.py", "apps/collector/export.py",
        "config/collector.json", "config/search/international.json",
        "tools/__init__.py", "tools/discover_jobs.py", "tools/discovery/__init__.py",
        "tools/discovery/experience.py", "tools/discovery/filtering.py",
        "tools/discovery/report.py", "tools/discovery/sources.py",
        "tools/discovery/verification.py", "tools/discovery/identity.py",
        "tools/discovery/content.py", "tools/discovery/robots_policy.py"),
    "analyzer": COMMON + CONTRACT + (
                          "apps/analyzer/ranking.py", "apps/analyzer/rank_demo.py", "apps/analyzer/gaps.py", "apps/analyzer/market.py", "apps/analyzer/dashboard.py", "apps/analyzer/panel.py",
                          "apps/analyzer/quarantine.py", "config/domains.json",
                          "config/search/international.json",
                          "apps/analyzer/__init__.py", "apps/analyzer/__main__.py",
                          "apps/analyzer/analysis.py", "config/analyzer.json"),
    "validator": COMMON + CONTRACT + ("apps/gateway/__init__.py", "apps/gateway/validator.py"),
    "issuer": COMMON + CONTRACT + ("apps/issuer/__init__.py", "apps/issuer/seal.py"),
    "importer": COMMON + CONTRACT + ("apps/analyzer/__init__.py", "apps/analyzer/importer.py",
                                     "apps/analyzer/public_store.py", "apps/analyzer/quarantine.py"),
}

# Only transform these reviewed versions. Drift requires review of extraction
# boundaries. These checks do not authenticate the checkout or dependencies.
INPUTS = {
    "tools/discovery/identity.py": ("tools/job_key.py", "461dd8c0fa5672095aedbca381b34dcfb8fafad09be0101df01d96fe1e473574"),
    "tools/discovery/content.py": ("tools/posting_guard.py", "d08e35bd4d6e9750ea243c15c31ba59dfc8d3880948b971fc956b2359f3e8835"),
    "tools/discovery/robots_policy.py": ("tools/robots_check.py", "2348aa5a852fc24050811c57b72cfa87eac83e90579bf93e942371663341c7a3"),
    "tools/discovery/filtering.py": ("tools/discovery/filtering.py", "b12a7b4170378b083f857a21715c9fb883e5ba817a3d1bd834f236d9f281a40d"),
    "tools/discover_jobs.py": ("tools/discover_jobs.py", "fbb177a7532aa42aca166b7cc63c301a48ff0473e7b152f49d0f86d1ffe30ed8"),
}


def project(name, data):
    if name not in INPUTS:
        return data
    if hashlib.sha256(data).hexdigest() != INPUTS[name][1]:
        raise ValueError("review changed extraction input")
    text = data.decode("utf8")

    def section(start, stop):
        return text[text.index(start):text.index(stop, text.index(start))].rstrip() + "\n"

    if name.endswith("/identity.py"):
        result = "import hashlib, re, unicodedata\n" + section("COMPANY_MAX =", "# A canonical key")
    elif name.endswith("/content.py"):
        result = ("import html, re\nfrom collections import Counter\n" +
                  section("NO_TEXT_VERDICT =", "def _inside_temp") +
                  section("EXCERPT = 120", "TEXT_MARKER ="))
    elif name.endswith("/robots_policy.py"):
        result = "from urllib.parse import unquote\n" + section("def _groups(", "def gate(")
    elif name.endswith("/filtering.py"):
        result = text.replace("tools.job_key", ".identity").replace("tools.posting_guard", ".content")
    else:
        # Keep replay, including the missing-archive guard. No CLI entry,
        # live flag, web client, remote fetch branches or live state update.
        result = text[:text.index("if __name__")].rstrip() + "\n"
        for line in ("from tools.discovery.web import Public", "from urllib.parse import urlsplit",
                     "    parser.add_argument('--live',action='store_true')",
                     "        host=urlsplit(url).netloc", "        web=clients.setdefault(host,Public(host))"):
            result = result.replace(line + "\n", "")
        result = result.replace(section("                elif args.live:", "                elif u in cache:"), "")
        result = result.replace(section("    if args.live:", "    (OUT/'report.md')"), "")
        result = (result.replace("clients, candidates, rejected, coverage = {},", "candidates, rejected, coverage =")
                  .replace("web.get(url) if args.live else ", "").replace("'live' if args.live else ", "")
                  .replace(" or (args.live and args.as_of)", "").replace("not args.live and ", "")
                  .replace("if not args.live:\n        for path", "for path")
                  .replace("            with path.open()", "        with path.open()")
                  .replace("                cache[f.readline()", "            cache[f.readline()")
                  .replace("cfg,args.live)", "cfg,False)"))
        if any(token in result for token in ("args.live", "web.", "Public", "--live")):
            raise ValueError("unexpected network path")
    return result.encode("utf8")


def regular(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError("expected independent regular file")
    return info.st_size


def directory(path):
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError("absolute directory required")
    for item in (*reversed(path.parents), path):
        if not stat.S_ISDIR(item.lstat().st_mode):
            raise ValueError("linked or invalid directory")


def contents(role, *, mode='demo', pin=None):
    result = {}
    for name in ROLES[role]:
        if name in ("launch.py", "tools/__init__.py"):
            continue
        source = ROOT / INPUTS.get(name, (name,))[0]
        directory(source.parent)
        regular(source)
        result[name] = project(name, source.read_bytes())
    if role == "collector":
        result["tools/__init__.py"] = b""
    if mode not in ("demo","fixture","public") or (pin is not None and
            (mode == "demo" or role != "analyzer" or len(pin) != 64 or
             any(c not in "0123456789abcdef" for c in pin))):
        raise ValueError("invalid acceptance build")
    if mode != "demo":
        result["apps/transfer/__init__.py"] = f"MODE = {mode!r}\n".encode()
        if role == "analyzer":
            import json
            if pin is None:
                raise ValueError("approved acceptance snapshot required")
            config = json.loads(result["config/domains.json"])
            config["snapshot_sha256"] = pin
            result["config/domains.json"] = json.dumps(config,sort_keys=True).encode()
    template = ROOT / "tools/runtime_bootstrap.py"
    directory(template.parent)
    regular(template)
    hashes = {name: hashlib.sha256(data).hexdigest() for name, data in result.items()}
    launch = template.read_text(encoding="utf8")
    launch = launch.replace("ROLE = None  # builder role", f"ROLE = {role!r}")
    launch = launch.replace("FILES = {}  # builder digests", f"FILES = {hashes!r}")
    checks = {
        "issuer": "from apps.issuer import seal",
        "importer": ("from apps.analyzer import importer\n"
                     "        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey"),
        "validator": "from apps.gateway import validator",
    }
    if launch.count("pass  # role check") != 1:
        raise ValueError("invalid bootstrap template")
    launch = launch.replace("pass  # role check", checks.get(role, "require(False)"))
    if set(result) | {"launch.py"} != set(ROLES[role]) or "ROLE = None" in launch or "FILES = {}" in launch:
        raise ValueError("invalid bootstrap template")
    result["launch.py"] = launch.encode("utf8")
    return result


def verify(role, root, **policy):
    directory(root)
    expected = contents(role, **policy)
    dirs = {p for name in expected for p in Path(name).parents}

    def visit(folder):
        for item in folder.iterdir():
            rel = item.relative_to(root)
            if rel in dirs:
                directory(item)
                visit(item)
            else:
                data = expected.pop(rel.as_posix(), None)
                if data is None or regular(item) != len(data) or item.read_bytes() != data:
                    raise ValueError("unexpected or changed file")

    visit(root)
    if expected:
        raise ValueError("incomplete distribution")


def build(role, root, **policy):
    if root.name in ("", ".."):
        raise ValueError("new role directory required")
    directory(root.parent)
    files = contents(role, **policy)
    root.mkdir(mode=0o700)
    for name, data in files.items():
        dest = root / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("xb") as stream:
            stream.write(data)
    verify(role, root, **policy)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("action", choices=("build", "verify"))
    parser.add_argument("role", choices=ROLES)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    (build if args.action == "build" else verify)(args.role, args.directory)
