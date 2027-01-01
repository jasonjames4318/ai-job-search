"""Offline R4.4.2a checks. Every observation here is synthetic."""
import csv
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from unittest import TestCase
from unittest.mock import patch

from apps.transfer.contracts import records
from tools import acceptance as runner
from tools import runtime_dist
from tests import test_runtime_dist

SAMPLE = json.loads(Path(__file__).with_name("acceptance-fixture.jsonl").read_bytes())


def fixture(n, **values):
    return SAMPLE | dict(req=str(n),listing=f"https://fixture.example.invalid/jobs/{n}",
                         application=f"https://fixture.example.invalid/jobs/{n}/apply") | values


class Acceptance(TestCase):
    def execute(self, rows, mode="fixture", success=True):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            intake = folder/"ads.jsonl"
            intake.write_bytes(rows if isinstance(rows,bytes) else
                               b"".join(json.dumps(row).encode()+b"\n" for row in rows))
            intake.chmod(0o600)
            result = subprocess.run([sys.executable,"-I","-S","-B",runner.__file__,
                                     "--offline","--mode",mode,"--as-of","2026-03-30"],
                                    cwd=folder,capture_output=True,stdin=subprocess.DEVNULL,
                                    env={},timeout=45)
        if result.stdout:
            base = Path(result.stdout.decode().splitlines()[0].split()[-1])
            self.assertEqual(base.parent,Path("/tmp"))
            self.assertTrue(base.name.startswith("career-acceptance-"))
            self.addCleanup(self.cleanup_run,base)
        self.assertEqual(result.returncode==0,success,result.stderr)
        if not success:
            self.assertNotIn(b"Dashboard:",result.stdout)
            self.assertNotIn(b"Traceback",result.stderr)
            return
        return base

    @staticmethod
    def cleanup_run(base):
        base.chmod(0o700)
        for directory in base.rglob("*"):
            if directory.is_dir() and not directory.is_symlink():
                directory.chmod(0o700)
        shutil.rmtree(base)

    def test_outcomes_and_labels(self):
        rows = [SAMPLE,SAMPLE,fixture(2,title="Senior Power Electronics Engineer"),
                fixture(3,published=None),fixture(4),fixture(4,application=SAMPLE["application"]),
                fixture(5,description=SAMPLE["description"]+" Visa sponsorship available. No sponsorship.")]
        base = self.execute(rows)
        with (base/"comparison.csv").open() as stream:
            ledger = list(csv.DictReader(stream))
        self.assertEqual([r["outcome"] for r in ledger],
                         ["accepted","duplicate","excluded","accepted","review","review","quarantined"])
        self.assertEqual([r["sha256"] for r in ledger],
                         [sha256(json.dumps(item).encode()).hexdigest() for item in rows])
        payload = (base/"media/records.json").read_bytes()
        with self.assertRaises(ValueError):
            records(payload)  # ordinary demo rejects acceptance payloads
        self.assertEqual(json.loads((base/"media/manifest.json").read_bytes())["feed"],"acceptance.fixture.jobs")
        result = json.loads((base/"analyzer/.job-private/components/analyzer/intelligence.json").read_bytes())
        self.assertFalse(result["production"])
        self.assertTrue(result["synthetic_candidate"])
        self.assertEqual(result["sample_size"],2)
        evidence = result["market"]["evidence"]["Fixture/1"]
        self.assertEqual(evidence["input_sha256"],ledger[0]["sha256"])
        self.assertEqual(evidence["compensation"]["description"],SAMPLE["description"])
        for key in ("listing","application","published","retrieved"):
            self.assertEqual(evidence[key],SAMPLE[key])
        html = (base/"analyzer-data/dashboard.html").read_text()
        self.assertIn("SYNTHETIC TEST ADVERTISEMENTS",html)
        self.assertNotIn('href="https:',html)
        self.assertIn("Production disabled",html)

    def test_offline_inheritance(self):
        # Socket creation alone (no destination, no connection) must be denied.
        code = ("import errno,runpy,socket,sys\n"
                "runpy.run_path('benchmarks/offline.py')['offline']()\n"
                "try: socket.socket()\n"
                "except OSError as exc: sys.exit(0 if exc.errno==errno.EPERM else 2)\n"
                "sys.exit(1)")
        subprocess.run([sys.executable,"-I","-S","-B","-c",code],check=True,cwd=runner.ROOT)

    def test_bad_inputs(self):
        for raw in (b'{',b'{"mode":"fixture","mode":"fixture"}',b'x'*32769,b'x'*(8*1024**2+1),
                    [fixture(1,mode="public")], [fixture(1,production=True)],
                    [fixture(1,salary="EUR 99999")]):
            self.execute(raw,success=False)
        for url in ("https://fixture.example.invalid.attacker.invalid/a","https://user@fixture.example.invalid/a",
                    "https://127.0.0.1/a","file:///tmp/x","javascript:alert(1)"):
            self.execute([fixture(1,application=url)],success=False)
        self.execute([SAMPLE],mode="public",success=False)

    def test_no_authorization_from_stdin(self):
        with patch.object(sys.stdin,"isatty",return_value=False):
            with self.assertRaises(ValueError):
                runner.approve("public","fixture check","0"*64)

    def test_incomplete_analysis(self):
        body = SAMPLE["description"]+" No sponsorship."
        def complete(n, **changes):
            return fixture(n,deadline="2026-04-15",description=body) | changes
        unclear = body.replace("Requires 2 years of experience.", "5 years of experience preferred.")
        sparse = body.split("Requires")[0] + " Independent testing of industrial power conversion hardware."
        rows = [complete(10,application=None), complete(11,published=None),
                complete(12,salary=None,description=body.replace(SAMPLE["salary"],"")),
                complete(13,description=unclear),
                fixture(14,description=sparse,salary=None,application=None,published=None),
                fixture(15,description=body.replace("Requires 2","Requires 8"),published=None),
                fixture(16,application=None,published="2025-01-01"),
                fixture(17,published=None,deadline="2026-03-29"),
                complete(18)]
        base = self.execute(rows)
        report = json.loads((base/"analyzer/.job-private/components/analyzer/intelligence.json").read_bytes())
        jobs = {j["req"]:j for j in report["rankings"]}
        self.assertEqual(set(jobs),{"10","11","12","13","14","18"})
        self.assertEqual(report["gaps"]["dated"],4)
        self.assertEqual(report["market"]["sample_size"],6)
        self.assertEqual(jobs["10"]["application_readiness"],"unavailable")
        self.assertEqual(jobs["11"]["freshness"],"unknown")
        self.assertEqual(report["market"]["evidence"]["Fixture/12"]["compensation"]["classification"],"missing")
        for key in ("13","14"):
            self.assertEqual(jobs[key]["years"],[])
            self.assertIsNone(jobs[key]["components"]["experience"])
        for key in ("10","11","12","13","14"):
            self.assertTrue(jobs[key]["review_only"])
            self.assertEqual(jobs[key]["eligibility"]["status"],"unknown")
        self.assertEqual(jobs["18"]["years"],[2])
        self.assertFalse(jobs["18"]["review_only"])
        self.assertEqual(jobs["18"]["eligibility"]["status"],"confirmed")
        with (base/"comparison.csv").open() as stream:
            ledger = list(csv.DictReader(stream))
        self.assertEqual([r["outcome"] for r in ledger],["accepted"]*5+["excluded"]*3+["accepted"])
        self.assertEqual(ledger[0]["reason"],"analyzed for manual review")
        html = (base/"analyzer-data/dashboard.html").read_text()
        for label in ("Application readiness: unavailable","Freshness: unknown","Manual review only"):
            self.assertIn(label,html)

    def test_missing_fields_do_not_bypass_validation(self):
        for changes in (dict(application="javascript:alert(1)"),dict(company="Unknown"),
                        dict(listing=None),dict(deadline="2026-02-31"),dict(description="bad"+chr(0x202e))):
            self.execute([fixture(90,published=None,salary=None)|changes],success=False)
        base = self.execute([fixture(1,application=None,published="2026-03-31")])
        self.assertFalse((base/"media").exists())
        self.assertIn("review",(base/"comparison.csv").read_text())

    def test_acceptance_signature_and_pin(self):
        base = self.execute([SAMPLE])
        media = base/"media"
        # Reuse the isolated loader. A substituted key cannot verify even an intact package.
        d = test_runtime_dist.Distributions()
        d.base = base
        d.execute(base/"importer", "from apps.analyzer.importer import import_demo;"
                  "import_demo(root.parent/'media', pinned_key=bytes(32))",1)
        # Keep a valid verification key but substitute the signed payload.
        target = media/"records.json"
        target.chmod(0o600)
        target.write_bytes(target.read_bytes().replace(b"IGBT",b"GaNx"))
        d.execute(base/"importer", "from apps.analyzer.importer import import_demo;"
                  "import_demo(root.parent/'media', pinned_key=(root.parent/'issuer-public.bin').read_bytes())",1)
        db = base/"analyzer/.job-private/components/analyzer/imported.sqlite"
        db.write_bytes(db.read_bytes()+b"x")
        d.execute(base/"analyzer","from apps.analyzer.rank_demo import main;"
                  "main(integrated=True,dashboard=True,quiet=True)",1)
        self.assertEqual(len(list((base/"analyzer-data").iterdir())),1)
        self.assertEqual(set(runtime_dist.contents("validator",mode="fixture")),
                         set(runtime_dist.ROLES["validator"]))

    def test_description_audit(self):
        original = "é\u00adA\u00ad " + SAMPLE["description"]
        self.execute([fixture(90,description=original)],success=False)
        row = fixture(90,mode="public",source="Hitachi",company="HITACHI VANTARA LLC",
                      country="US",listing="https://careers.hitachi.com/synthetic/90",
                      application=None,description=original)
        base = self.execute([row],mode="public")
        raw = json.dumps(row).encode()
        self.assertEqual((base/"ads.jsonl").read_bytes(),raw+b"\n")
        self.assertEqual(json.loads((base/"normalization.json").read_bytes()),[dict(
            line=1,input_sha256=sha256(raw).hexdigest(),removed="U+00AD",count=2,
            positions_1_based=[2,4],original_description_sha256=sha256(original.encode()).hexdigest(),
            normalized_description_sha256=sha256(("éA "+SAMPLE["description"]).encode()).hexdigest())])

    def test_public_identity_and_country(self):
        # Synthetic observations only. Stop at the unsigned Collector boundary.
        d = test_runtime_dist.Distributions()
        d.setUp()
        self.addCleanup(d.doCleanups)
        root = d.base/"collector"
        (d.base/"collector-data").mkdir()
        runtime_dist.build("collector",root,mode="public")
        def hitachi(n, country):
            url = f"https://careers.hitachi.com/synthetic/{n}"
            return fixture(n,mode="public",source="Hitachi",company="HITACHI VANTARA LLC",
                           country=country,location="Synthetic test site",
                           listing=url,application=url+"/apply")
        us, it = hitachi(81,"US"), hitachi(82,"IT")
        old = hitachi(83,"DE") | {"company":"Hitachi Global"}
        excluded = self.execute([us],mode="public")
        self.assertFalse((excluded/"media").exists())
        self.assertFalse((excluded/"normalization.json").exists())
        self.assertEqual((excluded/"ads.jsonl").read_bytes(),json.dumps(us).encode()+b"\n")
        with (excluded/"comparison.csv").open() as stream:
            entry, = csv.DictReader(stream)
        self.assertEqual(entry,dict(mode="public",line="1",sha256=sha256(json.dumps(us).encode()).hexdigest(),
                                    outcome="excluded",reason="outside geographic scope"))
        work = d.base/"collector-data"
        (work/"input").write_bytes(b"\n".join(json.dumps(j).encode() for j in (us,it,old)))
        d.child(root, """
from apps.collector.discovery import acceptance
from apps.transfer.contracts import records, encode
from datetime import date
from hashlib import sha256
import json
raw = Path("input").read_bytes()
us, it, old = map(json.loads,raw.splitlines())
def run(data):
    return acceptance(data,date(2026,3,30))
payload, ledger = run(raw)
assert ledger[0] == [1,sha256(raw.splitlines()[0]).hexdigest(),"excluded","outside geographic scope"]
assert run(encode(us))[0] == b""
assert run(encode(dict(us,application=None,published=None)))[1][0][2:] == ledger[0][2:]
partial = records(run(encode(dict(it,application=None,published=None)))[0])[0]
assert partial["application"] is None and partial["published"] is None
rows = records(payload)
assert [(j["company"],j["country"]) for j in rows] == [(it["company"],"IT"),(old["company"],"DE")]
assert run(raw.split(b'\\n',1)[1])[0] == payload
shy = chr(173)
changed = dict(it,description=it["description"]+shy)
audit = []
processed, _ = acceptance(encode(changed),date(2026,3,30),normalizations=audit)
assert records(processed)[0] == dict(rows[0],input_sha256=sha256(encode(changed)).hexdigest())
for bad in ([dict(changed,description=changed["description"]+chr(c)) for c in
             (0x202e,0x2066,0x2067,0x2068,0x2069,0x200b)] +
            [dict(changed,**{k:it[k]+shy}) for k in ("company","req","listing","country","retrieved","salary")] +
            [dict(changed,description="X"*16384+shy,salary=None),
             dict(changed,description=it["description"].replace("EUR","EU"+shy+"R"))]):
    try: acceptance(encode(bad),date(2026,3,30),normalizations=[])
    except ValueError: pass
    else: raise AssertionError("invalid normalization accepted")
for bad in [dict(us,country=c) for c in ("ZZ","XX","us","USA","UK"," US")] + [
    dict(us,company="Hitachi Vantara LLC"),dict(us,company="HITACHI VANTARA LLC "),
    dict(us,company="Unapproved"),dict(us,listing="https://careers.hitachi.com.invalid/test"),
    dict(us,source="ZF",listing="https://jobs.zf.com/test",application=None)]:
    try: run(encode(bad))
    except ValueError: pass
    else: raise AssertionError("invalid intake accepted")
try: records(encode({"records":[dict(rows[0],country="US")]}))
except ValueError: pass
else: raise AssertionError("transfer scope widened")
for pair in ((us,dict(us,country="IT")),(dict(us,country="IT"),us)):
    data, outcomes = run(b'\\n'.join(map(encode,pair)))
    assert not data and sorted(row[2] for row in outcomes)==["excluded","review"]
Path("payload").write_bytes(payload)
""")
        importer = d.base/"importer"
        (d.base/"importer-data").mkdir()
        runtime_dist.build("importer",importer,mode="public")
        d.child(importer, """
from apps.analyzer.quarantine import reasons
from apps.transfer.contracts import records
rows = records((root.parent/"collector-data/payload").read_bytes())
assert not any(map(reasons,rows))
assert "identity" in reasons(dict(rows[0],company="Unknown"))
""")

    def test_public_exception_not_available_to_fixtures(self):
        self.execute([fixture(1,country="US")],success=False)
        self.execute([fixture(1,company="HITACHI VANTARA LLC")],success=False)
