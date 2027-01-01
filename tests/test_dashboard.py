"""Static rendering and isolated, pinned report checks."""
from html.parser import HTMLParser
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from apps.analyzer.dashboard import render, CSS, publish
from apps.transfer.contracts import encode
from tests.test_intelligence import report, snapshot
from tests.test_ranking import CONFIG, PROFILE, runtime_dist, test_runtime_dist, vacancy


class Markup(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


class Dashboard(TestCase):
    def test_domains_and_empty(self):
        rows,_,pin = snapshot(self, [vacancy(1),vacancy(2,title="Food Engineer",description="HACCP required."),
                                     vacancy(3,title="Software Engineer",description="SQL required.")])
        for domain in ("power","food","computing"):
            data = report(rows,PROFILE | dict(domain=domain,skills=[])) | dict(snapshot_sha256=pin)
            html = render(data).decode()
            self.assertEqual(data["sample_size"],1)
            self.assertIn(data["rankings"][0]["title"],html)
            self.assertIn("Usable: 0 / 1",html)
            self.assertIn("Eligibility unknown",html)
            self.assertIn("Missing or unresolved",html)
            self.assertIn(pin,html)
            self.assertIn("may not represent",html)
            self.assertIn("Production disabled",html)
            self.assertEqual(render(data),html.encode())
        empty = report(rows,countries=["DE"]) | dict(snapshot_sha256=pin)
        self.assertIn(b"No matching vacancies",render(empty))
        self.assertIn(b"Usable: 0 / 0",render(empty))
        for bad in (dict(schema="unknown"), dict(sample_size=2)):
            with self.assertRaises(ValueError):
                render(empty | bad)

    def test_inert_markup(self):
        rows,_,pin = snapshot(self,[vacancy(1)])
        data = report(rows) | dict(snapshot_sha256=pin)
        # Defense in depth after the normal upstream quarantine.
        payload = '"><script>alert(1)</script><img src="https://invalid.invalid" onerror="x">javascript:x'
        data["rankings"][0]["title"] = payload
        data["market"]["limitations"].append(payload)
        data["market"]["dimensions"]["region"]["groups"][payload] = dict(count=1)
        html = render(data).decode()
        self.assertNotIn(payload,html)
        self.assertIn("&lt;script&gt;",html)
        parser = Markup()
        parser.feed(html)
        self.assertEqual(html.count('<section id="s'),7)
        for tag,attrs in parser.tags:
            self.assertNotIn(tag,("script","iframe","link","img","object","form","base"))
            self.assertFalse(any(k.startswith("on") or k in ("src","style") for k in attrs))
            if "href" in attrs:
                self.assertRegex(attrs["href"],r"^#s[1-7]$")
        self.assertIn("default-src 'none'",html)
        self.assertNotRegex(CSS,r"url\(|@import")

    def test_source_statistics(self):
        rows,_,pin = snapshot(self,[vacancy(i,salary=s,description="SiC required. Salary "+s+".")
                                    for i,s in enumerate(("EUR 42000 annually","EUR 48000 annually",
                                                         "Up to EUR 52000 annually","EUR 50000-60000 annually"))])
        data = report(rows) | dict(snapshot_sha256=pin)
        html = render(data).decode()
        self.assertIn("Usable: 3 / 4",html)
        self.assertIn("<td>45000.0</td>",html)
        self.assertIn("50000 – 60000",html)
        self.assertIn("<td>upper_bound</td><td>1</td>",html)
        for j in data["rankings"]:
            self.assertIn(f'{j["score"]}/100',html)
        self.assertIn("4 of 4 vacancies with evidence",html)

    def test_isolated_export(self):
        rows,raw,pin = snapshot(self,[vacancy(1)])
        d = test_runtime_dist.Distributions()
        d.setUp()
        self.addCleanup(d.doCleanups)
        old = runtime_dist.project
        def provision(name,data):
            if name == "config/domains.json":
                return json.dumps(CONFIG | {"snapshot_sha256":pin}).encode()
            return old(name,data)
        with patch.object(runtime_dist,"project",provision):
            root = d.package("analyzer")
        slot = root/".job-private/components/analyzer"
        slot.mkdir(parents=True)
        (slot/"profile.json").write_text(json.dumps(PROFILE))
        db = slot/"imported.sqlite"
        db.write_bytes(raw)
        output = d.base/"analyzer-data"
        output.chmod(0o700)
        target = output/"dashboard.html"
        code = "sys.argv=['demo','--dashboard-demo']; runpy.run_module('apps.analyzer',run_name='__main__')"
        d.child(root,code.replace("--dashboard-demo","--intelligence-demo"))
        source = slot/"intelligence.json"
        expected = report(rows) | dict(snapshot_sha256=pin)
        self.assertEqual(source.read_bytes(),encode(expected))
        for bad in (b'{',encode(expected | dict(schema="v2")),encode(expected | dict(sample_size=8))):
            source.write_bytes(bad)
            d.child(root,code,1)
            self.assertFalse(target.exists())
        source.write_bytes(encode(expected))
        db.write_bytes(raw+b"x")
        d.child(root,code,1)
        db.write_bytes(raw)
        (slot/"profile.json").write_text(json.dumps(PROFILE | dict(skills=[])))
        d.child(root,code,1)
        self.assertFalse(target.exists())
        (slot/"profile.json").write_text(json.dumps(PROFILE))
        d.child(root,code)
        self.assertEqual(target.read_bytes(),render(expected))
        self.assertEqual(target.stat().st_mode & 0o777,0o600)
        d.child(root,code)
        self.assertEqual((output/"dashboard-000002.html").read_bytes(),render(expected))


class OutputBoundary(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.parent = self.base/"roles"
        self.root = self.parent/"analyzer"
        self.root.mkdir(parents=True)
        (self.root/"launch.py").touch()
        self.out = self.parent/"analyzer-data"
        self.out.mkdir(mode=0o700)
        self.source = self.base/"intelligence.json"
        rows,_,pin = snapshot(self,[vacancy(1)])
        self.data = report(rows) | dict(snapshot_sha256=pin)
        self.source.write_bytes(encode(self.data))
        self.addCleanup(self.parent.chmod,0o700)

    def export(self, cwd, root=None):
        self.parent.chmod(0o555)
        before = Path.cwd()
        try:
            os.chdir(cwd)
            with patch("apps.analyzer.dashboard.ROOT", root or self.root):
                publish(self.source,self.data,encode(self.data))
        finally:
            os.chdir(before)
            self.parent.chmod(0o700)

    def reject(self, cwd, root=None):
        with self.assertRaises((ValueError,OSError)):
            self.export(cwd,root)
        self.assertFalse((cwd/"dashboard.html").exists())

    def test_bare_repository(self):
        repo = self.base/"demo.git"
        heads = repo/"refs/heads"
        heads.mkdir(parents=True,mode=0o700)
        (repo/"HEAD").write_text("ref: refs/heads/main\n")
        (repo/"objects").mkdir()
        self.reject(heads)
        # Also reject an otherwise valid fixed slot nested inside a bare repo.
        (self.base/"HEAD").write_text("ref: refs/heads/main\n")
        (self.base/"objects").mkdir()
        self.reject(self.out)

    def test_metadata_and_runtime_ancestors(self):
        marker = self.base/".git"
        marker.mkdir()
        (marker/"HEAD").touch()
        self.reject(self.out)
        (marker/"HEAD").unlink()
        marker.rmdir()
        marker.write_text("gitdir: ../demo/.git/worktrees/test\n")
        self.reject(self.out)
        marker.unlink()
        for name in ("commondir","gitdir","launch.py"):
            (self.base/name).touch()
            self.reject(self.out)
            (self.base/name).unlink()

    def test_untrusted_destination(self):
        other = self.base/"outside"
        other.mkdir(mode=0o700)
        with patch.dict(os.environ, {"PWD":str(other),"DASHBOARD_OUTPUT":str(other),
                                    "ROOT":str(other),"TMPDIR":str(other)}):
            self.reject(other)
            self.reject(self.out/"../../outside")
            self.reject(self.out, self.parent/"../roles/analyzer")
        self.out.chmod(0o750)
        self.reject(self.out)

    def test_linked_components(self):
        alias = self.base/"alias"
        alias.symlink_to(self.parent, target_is_directory=True)
        self.reject(self.out, alias/"analyzer")
        other = self.base/"other"
        other.mkdir(mode=0o700)
        self.out.rmdir()
        self.out.symlink_to(other, target_is_directory=True)
        self.reject(self.out)

    def test_exclusive_private_file(self):
        target = self.out/"dashboard.html"
        victim = self.base/"victim"
        target.symlink_to(victim)
        with self.assertRaises(ValueError):
            self.export(self.out)
        self.assertFalse(victim.exists())
        target.unlink()
        self.export(self.out)
        self.assertEqual(target.stat().st_mode & 0o777,0o600)
        self.assertEqual(target.read_bytes(),render(self.data))
        self.export(self.out)
        self.assertEqual((self.out/"dashboard-000002.html").read_bytes(),target.read_bytes())
        self.assertEqual(target.read_bytes(),render(self.data))

    def test_interrupted_version_preserves_original(self):
        self.export(self.out)
        target = self.out/"dashboard.html"
        previous = target.read_bytes()
        for boundary in ("fsync","link"):
            with patch("apps.analyzer.dashboard.os."+boundary,side_effect=OSError):
                with self.assertRaises(OSError):
                    self.export(self.out)
            self.assertEqual(list(self.out.iterdir()),[target])
            self.assertEqual(target.read_bytes(),previous)
        target.chmod(0o644)
        with self.assertRaises(ValueError):
            self.export(self.out)
