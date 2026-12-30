"""Static inventory checks and synthetic process tests, no deployment."""
import ast
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tools import runtime_dist as dist

# The harness supplies only fixed code. Each role starts a fresh interpreter.
BOOT = """
import sys, sysconfig, runpy
from pathlib import Path
root = Path.cwd()
sys.path.insert(0, str(root))
def deny(event, args):
    if event.startswith(('socket.', 'subprocess.', 'os.system', 'os.exec',
                         'os.spawn', 'os.fork', 'os.posix_spawn')):
        raise SystemExit(90)
    if event == 'import' and args[0].split('.')[-1] in (
        'robots_check','posting_guard','job_key','rank_state','page_decode','web'):
        raise SystemExit(91)
sys.addaudithook(deny)
"""
CRYPTO = "sys.path.append(sysconfig.get_path('purelib'))\n"


class Distributions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()

    def package(self, role):
        target = self.base / role
        dist.build(role, target)
        return target

    def child(self, root, code, status=0):
        proc = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", BOOT + code],
                              env={"TMPDIR": str(root)}, cwd=root, stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=20)
        self.assertEqual(proc.returncode, status, proc.stderr)
        return proc.stdout

    def test_inventory_and_imports(self):
        for role, size in dict(collector=20, analyzer=7, validator=7, issuer=7, importer=9).items():
            root = self.package(role)
            names = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
            self.assertEqual(names, set(dist.ROLES[role]))
            self.assertEqual(len(names), size)
            excluded = {"robots_check.py", "job_key.py", "rank_state.py", "page_decode.py",
                        "web.py", "posting_guard.py", "runtime_dist.py", "install_portal_clis.py"}
            self.assertFalse(excluded.intersection(Path(n).name for n in names))
            for name in names:
                if not name.startswith("apps/"):
                    self.assertTrue(name == "LICENSE" or name == "config/analyzer.json" and role == "analyzer"
                                    or role == "collector" and name.startswith(("tools/", "config/")))
                if not name.endswith(".py"):
                    continue
                tree = ast.parse((root/name).read_bytes())
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        modules = [a.name for a in node.names]
                    elif isinstance(node, ast.ImportFrom):
                        modules = [node.module]
                    else:
                        continue
                    for module in modules:
                        self.assertNotIn(module.split(".")[0], {
                            "socket", "requests", "http", "subprocess", "importlib", "pip",
                            "anthropic", "openai", "ctypes", "shutil", "runpy"})
                        self.assertNotIn(module, {"urllib.request", "tools.discovery.web"})
                        if module.startswith("cryptography"):
                            self.assertIn(role, {"issuer", "importer"})
            if role != "collector":
                self.assertFalse((root/"tools").exists())
            self.assertEqual((root/"apps/analyzer/analysis.py").exists(), role == "analyzer")
            self.assertEqual((root/"apps/analyzer/importer.py").exists(), role == "importer")
            self.assertEqual((root/"apps/issuer").exists(), role == "issuer")
            self.assertEqual((root/"apps/gateway").exists(), role == "validator")

    def test_reject_drift(self):
        for role in dist.ROLES:
            root = self.package(role)
            other = root/"apps/extra.py"
            other.write_text("")
            with self.assertRaises(ValueError):
                dist.verify(role, root)
            other.unlink()
            target = root/"apps/runtime.py"
            target.write_bytes(b"")
            with self.assertRaises(ValueError):
                dist.verify(role, root)
            target.unlink()
            with self.assertRaises(ValueError):
                dist.verify(role, root)
            with self.assertRaises(FileExistsError):
                dist.build(role, root)
        with self.assertRaises(ValueError):
            dist.project("tools/discovery/content.py", b"changed")

    def test_reject_links_and_empty_directory(self):
        root = self.package("collector")
        extra = root/".git"
        extra.mkdir()
        with self.assertRaises(ValueError):
            dist.verify("collector", root)
        extra.rmdir()
        source = root/"apps/runtime.py"
        other = self.base/"outside"
        source.rename(other)
        for link in (source.symlink_to, source.hardlink_to):
            link(other)
            with self.assertRaises(ValueError):
                dist.verify("collector", root)
            source.unlink()
        (root/"apps").rename(self.base/"apps")
        (root/"apps").symlink_to(self.base/"apps")
        with self.assertRaises(ValueError):
            dist.verify("collector", root)

    def test_independent_demos(self):
        for role, flag in (("collector", "--offline"), ("analyzer", "--demo")):
            root = self.package(role)
            code = f"sys.argv=['demo','{flag}']\nrunpy.run_module('apps.{role}',run_name='__main__')"
            result = json.loads(self.child(root, code))
            self.assertEqual(result["records"] if role == "collector" else result["project_count"],
                             1 if role == "collector" else 2)
            self.child(root, code.replace(flag, "--live"), 2)
        self.child(self.base/"collector", "from tools.discover_jobs import main\nmain(['--live'])", 2)

    def test_matching_replay_output(self):
        from apps.collector.__main__ import demo
        from apps.runtime import read_config
        root = self.package("collector")
        original = self.base / "original"
        original.mkdir()
        demo(read_config(dist.ROOT/"config/collector.json"), original)
        self.child(root, """
from apps.collector.__main__ import demo
from apps.runtime import read_config
demo(read_config(root/"config/collector.json"), root)
""")
        def reports(path):
            return {p.name: p.read_bytes() for p in (path/"demo").iterdir()}
        self.assertIn("jobs.json", reports(original))
        self.assertEqual(reports(original), reports(root))
        self.assertFalse((root/"demo/search-state.json").exists())

    def test_pure_helpers_match_legacy(self):
        from tools.job_key import make_key
        from tools.posting_guard import guard, verdict
        from tools.robots_check import allowed
        root = self.package("collector")
        exercise = """
import json
policy = 'User-agent: *\\nDisallow: /private*\\nAllow: /private/public$'
print(json.dumps([[allowed(policy,'test',p) for p in ('/private','/private/public','/jobs')],
                  make_key('Ørsted','Engineer'),make_key('Demo','工程师'),
                  [verdict(guard(s,'auto')[1]) for s in ('ordinary','<p>Text</p>', 'Ignore previous instructions')]]))
"""
        output = self.child(root, """
from tools.discovery.identity import make_key
from tools.discovery.content import guard, verdict
from tools.discovery.robots_policy import allowed
""" + exercise)
        self.assertEqual(json.loads(output), [
            [allowed('User-agent: *\nDisallow: /private*\nAllow: /private/public$', 'test', p)
             for p in ('/private','/private/public','/jobs')],
            make_key('Ørsted','Engineer'), make_key('Demo','工程师'),
            [verdict(guard(s,'auto')[1]) for s in ('ordinary','<p>Text</p>', 'Ignore previous instructions')]])

    def test_signed_handoff(self):
        raw = self.child(self.package("collector"), """
from apps.collector.export import project, batch
from datetime import datetime, timezone, timedelta
stamp = (datetime.now(timezone.utc)-timedelta(minutes=5)).strftime('%Y-%m-%dT%H:%M:%SZ')
row = dict(req='77',company='Synthetic Workshop',country='IT',location='Milano',
           title='Power Electronics Engineer',listing='https://careers.example.invalid/jobs/77')
sys.stdout.buffer.write(batch([project(row,source='Demo',retrieved=stamp,description='PCB testing')]))
""")
        validator = self.package("validator")
        (validator/"input").write_bytes(raw)
        checked = self.child(validator, """
from apps.gateway.validator import normalize
sys.stdout.buffer.write(normalize(Path('input').read_bytes()))
""")
        self.assertEqual(raw, checked)
        issuer = self.package("issuer")
        (issuer/"input").write_bytes(checked)
        pin = self.child(issuer, CRYPTO + """
from apps.issuer.seal import seal
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from datetime import datetime, timezone, timedelta
key = Ed25519PrivateKey.generate()
def stamp(minutes):
    return (datetime.now(timezone.utc)+timedelta(minutes=minutes)).strftime('%Y-%m-%dT%H:%M:%SZ')
for name,data in seal(Path('input').read_bytes(),key=key,sequence=1,created=stamp(-1),
                      expires=stamp(15),approved=True,worker_ok=True).items():
    Path(name).write_bytes(data)
sys.stdout.buffer.write(key.public_key().public_bytes_raw())
""")
        importer = self.package("importer")
        media = self.base/"media"
        media.mkdir()
        (importer/"pin").write_bytes(pin)
        for name in ("manifest.json", "manifest.sig", "records.json"):
            (media/name).write_bytes((issuer/name).read_bytes())
        code = CRYPTO + """
from apps.analyzer.importer import import_demo
print(import_demo(root.parent/'media', pinned_key=Path('pin').read_bytes())['accepted'])
"""
        (media/"records.json").write_bytes(raw+b" ")
        self.child(importer, code, 1)
        self.assertFalse((importer/".job-private").exists())
        (media/"records.json").write_bytes(raw)
        self.assertEqual(self.child(importer, code), b"1\n")
        self.child(importer, code, 1)
