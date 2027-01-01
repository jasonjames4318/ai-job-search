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
                         ["accepted","duplicate","excluded","review","review","review","quarantined"])
        self.assertEqual([r["sha256"] for r in ledger],
                         [sha256(json.dumps(item).encode()).hexdigest() for item in rows])
        payload = (base/"media/records.json").read_bytes()
        with self.assertRaises(ValueError):
            records(payload)  # ordinary demo rejects acceptance payloads
        self.assertEqual(json.loads((base/"media/manifest.json").read_bytes())["feed"],"acceptance.fixture.jobs")
        result = json.loads((base/"analyzer/.job-private/components/analyzer/intelligence.json").read_bytes())
        self.assertFalse(result["production"])
        self.assertTrue(result["synthetic_candidate"])
        self.assertEqual(result["sample_size"],1)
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

    def test_no_transfer(self):
        base = self.execute([fixture(1,application=None)])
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
