"""Headless panel actions and sealed Analyzer execution on synthetic data."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from apps.analyzer.panel import Session, Invalid, replace
from apps.analyzer.dashboard import settings
from apps.transfer.contracts import encode
from tests.test_intelligence import snapshot
from tests.test_ranking import CONFIG, runtime_dist, test_runtime_dist, vacancy


class Forms(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        mock = patch("apps.analyzer.panel.storage",return_value=self.base)
        mock.start()
        self.addCleanup(mock.stop)
        self.panel = Session()
        self.fields = self.panel.load(1)
        self.active = self.base/"dashboard.json"

    @property
    def path(self):
        digest = json.loads(self.active.read_bytes())["versions"]["-01"]
        return self.base/f"panel-profile-01-{digest}.json"

    def test_roundtrip(self):
        for i,domain,skill in ((1,"power","SiC"),(2,"food","HACCP"),(3,"computing","SQL")):
            values = self.panel.load(i)
            self.assertEqual(values["skills"],"")
            self.assertEqual(values["region"],"")
            values.update(domain=domain,skills=skill,years="0",region="South",country="IT, DE",
                          authorized="it",currency="eur",annual="48000",as_of="2025-01-01",
                          max_days="30",work_authorization="confirmed",min_score="0",sort="published")
            self.panel.save(values)
            loaded = self.panel.load(i)
            self.assertEqual(loaded["years"],"0")
            self.assertEqual(loaded["country"],"de, it")
            self.assertEqual(loaded["currency"],"EUR")
            self.assertEqual(loaded["skills"],skill)
            self.assertEqual(loaded["domain"],domain)
        other = self.panel.load(1)
        self.assertEqual(other["skills"],"SiC")
        self.assertEqual(other["country"],"")
        self.panel.save(other | {"years":"3"})
        self.assertEqual(json.loads(self.path.read_bytes())["years"],3)
        self.assertTrue(all(p.stat().st_mode & 0o777 == 0o600 for p in self.base.iterdir()))

    def test_invalid_before_write(self):
        for changes in (dict(domain="../food"),dict(output="elsewhere"),dict(profile="2"),
                        dict(authorized="IT",denied="IT"),dict(skills="SiC",missing_skills="sic"),
                        dict(years="81"),dict(currency="USD"),dict(annual="1"),dict(min_score="-1"),
                        dict(coverage="50"),dict(min_coverage="101"),dict(max_days="5"),
                        dict(country="XX"),dict(sort="compensation"),dict(direction="[exec whoami]")):
            with self.assertRaises(ValueError):
                self.panel.save(self.fields | changes)
        for i in ("../profile",True,0,100):
            with self.assertRaises(ValueError):
                self.panel.load(i)
        self.assertFalse(list(self.base.iterdir()))

    def test_stale_link_and_failed_save(self):
        stale = Session()
        stale.load(1)
        self.panel.save(self.fields)
        before = self.path.read_bytes()
        with self.assertRaises(ValueError):
            stale.save(self.fields | dict(years="4"))
        with patch("apps.analyzer.panel.os.replace",side_effect=OSError):
            with self.assertRaises(Invalid):
                self.panel.save(self.fields | dict(years="5"))
        self.assertEqual(self.path.read_bytes(),before)
        self.assertRaises(Invalid, Session)
        (self.base/".panel-pending").rename(self.base/"reviewed-interruption")
        self.assertFalse(list(self.base.glob(".panel-*")))
        self.path.chmod(0o644)
        with self.assertRaises(ValueError):
            self.panel.load(1)
        self.path.unlink()
        self.path.symlink_to(self.base/"dashboard.json")
        with self.assertRaises(ValueError):
            self.panel.load(1)

    def test_interruptions_and_explicit_recovery(self):
        old = self.fields | dict(skills="SiC",country="IT")
        new = self.fields | dict(skills="GaN",country="DE")
        self.panel.save(old)
        pending = self.base/".panel-pending"
        for step in ("profile","manifest","after_commit","cleanup"):
            panel = Session()
            panel.load(1)
            confirmed = self.active.read_bytes()
            def interrupt(path,raw,expected):
                if (step=="profile" and path.name.startswith("panel-profile-") or
                        step=="manifest" and path==self.active):
                    raise OSError()
                replace(path,raw,expected)
                if step=="after_commit" and path==self.active:
                    raise OSError()
            original = Path.unlink
            def unlink(path,**kw):
                if step=="cleanup" and path==pending:
                    raise OSError()
                original(path,**kw)
            with patch("apps.analyzer.panel.replace",interrupt), patch.object(Path,"unlink",unlink):
                with self.assertRaisesRegex(Invalid,"restore"):
                    panel.save(new)
            self.assertTrue(pending.exists())
            with self.assertRaisesRegex(Invalid,"restore"):
                Session()
            with self.assertRaises(ValueError):
                settings(self.base,panel.config,panel.geo)
            with patch("apps.analyzer.panel.analyze") as run:
                with self.assertRaises(ValueError):
                    self.panel.generate(old)
                run.assert_not_called()
            # Preserve the interrupted data and explicitly restore a known pair.
            self.active.rename(self.base/("archive-"+step))
            replace(self.active,confirmed,None)
            pending.rename(self.base/("pending-"+step))
            recovered = Session()
            v = recovered.load(1)
            self.assertEqual((v["skills"],v["country"]),("SiC","it"))
        recovered.save(new)
        v = Session().load(1)
        self.assertEqual((v["skills"],v["country"]),("GaN","de"))

    def test_corruption_and_missing_components(self):
        self.panel.save(self.fields | dict(skills="SiC",country="IT"))
        v = self.panel.load(1)
        doc = json.loads(self.active.read_bytes())
        doc["options"]["filters"]["country"] = ["de"]
        for path,wrong in ((self.active,encode(doc)),(self.path,encode(dict(
                json.loads(self.path.read_bytes()),skills=["GaN"])))):
            for bad in (None,b"{",wrong):
                archived = self.base/"saved"
                path.rename(archived)
                if bad is not None:
                    replace(path,bad,None)
                with self.assertRaises(Invalid):
                    Session()
                with self.assertRaises(Invalid):
                    self.panel.generate(v)
                with self.assertRaises(Invalid):
                    self.panel.load(2)
                path.unlink(missing_ok=True)
                archived.rename(path)
                self.assertEqual(self.panel.load(1),v)

    def test_first_save_interruption(self):
        with patch("apps.analyzer.panel.os.fsync",side_effect=OSError):
            with self.assertRaises(Invalid):
                self.panel.save(self.fields)
        self.assertFalse(list(self.base.iterdir()))
        link = os.link
        def fail_manifest(src,dst):
            if dst == self.active:
                raise OSError()
            link(src,dst)
        session = Session()
        session.load(1)
        with patch("apps.analyzer.panel.os.link",fail_manifest):
            with self.assertRaises(Invalid):
                session.save(self.fields)
        self.assertFalse(self.active.exists())
        with self.assertRaises(Invalid):
            Session()

    def test_tcl_payload_is_data(self):
        value = '[exec echo test]; $env(HOME) <script>'
        self.panel.save(self.fields | dict(region=value))
        self.assertEqual(self.panel.load(1)["region"],value.lower())
        with self.assertRaises(Invalid):
            self.panel.generate(self.fields)


class SealedPanel(TestCase):
    def test_cli_equivalence_and_boundaries(self):
        _,raw,pin = snapshot(self,[vacancy(1),vacancy(2,country="DE")])
        d = test_runtime_dist.Distributions()
        d.setUp()
        self.addCleanup(d.doCleanups)
        old = runtime_dist.project
        def provision(name,data):
            if name == "config/domains.json":
                return encode(CONFIG | {"snapshot_sha256":pin})
            return old(name,data)
        with patch.object(runtime_dist,"project",provision):
            root = d.package("analyzer")
        slot = root/".job-private/components/analyzer"
        slot.mkdir(parents=True)
        output = d.base/"analyzer-data"
        output.chmod(0o700)
        target = output/"dashboard.html"
        db = slot/"imported.sqlite"
        gui = "sys.argv=['demo','--panel-demo'];runpy.run_module('apps.analyzer',run_name='__main__')"
        d.child(root,gui,1)  # No local display in the restricted harness.
        d.child(root,gui.replace("'--panel-demo'","'--panel-demo','--output','/tmp'"),2)
        d.child(root,"import tkinter, tkinter.ttk; print(tkinter.Tcl().call('info','patchlevel'))")
        setup = "from apps.analyzer.panel import Session; s=Session(); v=s.load(1);"
        d.child(root,setup+"v.update(domain='power',country='IT',skills='SiC');s.save(v)")
        version = json.loads((slot/"dashboard.json").read_bytes())["versions"]["-01"]
        source = slot/f"intelligence-01-{version}.json"
        db.write_bytes(raw+b"x")
        d.child(root,setup+"s.generate(v)",1)
        self.assertFalse(source.exists())
        db.write_bytes(raw)
        saved = (slot/"dashboard.json").read_bytes()
        d.child(root,setup+"""
import os
original = os.replace
def interrupt(src,dst):
    if dst.name == 'dashboard.json':
        raise OSError()
    return original(src,dst)
os.replace = interrupt
v.update(skills='GaN',country='DE')
try: s.save(v)
except ValueError: pass
else: raise AssertionError
""")
        self.assertEqual((slot/"dashboard.json").read_bytes(),saved)
        d.child(root,setup+"s.generate(v)",1)
        d.child(root,gui.replace("--panel-demo","--intelligence-demo"),1)
        self.assertFalse(source.exists())
        self.assertFalse(target.exists())
        (slot/".panel-pending").rename(slot/"reviewed")
        d.child(root,setup+"assert v['skills']=='SiC' and v['country']=='it'; s.generate(v)")
        html = target.read_bytes()
        self.assertIn(b"Showing 1 of 2",html)
        canonical = source.read_bytes()
        d.child(root,setup+"s.generate(v)")
        second = output/"dashboard-000002.html"
        self.assertEqual(second.read_bytes(),html)
        second.unlink()
        self.assertEqual(target.read_bytes(),html)
        target.unlink()
        source.write_bytes(canonical+b"x")
        d.child(root,setup+"s.generate(v)",1)
        self.assertFalse(target.exists())
        source.unlink()
        for flag in ("--intelligence-demo","--dashboard-demo"):
            d.child(root,gui.replace("--panel-demo",flag))
        self.assertEqual(source.read_bytes(),canonical)
        self.assertEqual(target.read_bytes(),html)
        d.child(root,setup+"v.update(skills='GaN',country='DE');s.save(v);s.generate(v)")
        self.assertEqual(len(list(slot.glob("intelligence-01-*.json"))),2)
        self.assertEqual(source.read_bytes(),canonical)
        self.assertEqual(target.read_bytes(),html)
        self.assertNotEqual((output/"dashboard-000002.html").read_bytes(),html)
