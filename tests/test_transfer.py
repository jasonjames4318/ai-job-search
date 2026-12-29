"""Offline synthetic transfer acceptance tests. Signing keys live only in memory."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from apps import runtime
from apps.collector.export import project, batch
from apps.gateway.validator import normalize
from apps.issuer.seal import seal
from apps.analyzer.importer import import_demo
from apps.analyzer.public_store import database
from apps.transfer.contracts import LIMIT, META, encode, parse, records


def stamp(hours):
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")


class Transfer(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name).resolve()
        override = patch.object(runtime, "ROOT", home / "offline")
        override.start()
        self.addCleanup(override.stop)
        self.media = home / "media"
        self.media.mkdir()
        self.key = Ed25519PrivateKey.generate()
        self.pin = self.key.public_key().public_bytes_raw()
        fixture = runtime.read_config(Path(__file__).resolve().parents[1] / "config/collector.json")["fixture"]
        row = dict(req="77", company=fixture["employer"], title=fixture["title"],
                   location="Milano", country="IT", listing="https://careers.example.invalid/jobs/77",
                   private_note="omit-me")
        self.row = project(row, source="Demo", retrieved=stamp(-2), description=fixture["description"])
        self.raw = batch([self.row])
        self.issue()

    def issue(self, data=None, **changes):
        args = dict(key=self.key, sequence=1, created=stamp(-1), expires=stamp(1),
                    approved=True, worker_ok=True)
        files = seal(normalize(self.raw) if data is None else data, **(args | changes))
        for name, value in files.items():
            (self.media / name).write_bytes(value)

    def resign(self, **changes):
        raw = encode(json.loads((self.media / "manifest.json").read_bytes()) | changes)
        (self.media / "manifest.json").write_bytes(raw)
        (self.media / "manifest.sig").write_bytes(self.key.sign(raw))

    def load(self):
        return import_demo(self.media, pinned_key=self.pin)

    def counts(self):
        db = sqlite3.connect(database())
        try:
            return tuple(db.execute("SELECT COUNT(*) FROM " + table).fetchone()[0]
                         for table in ("jobs", "batches"))
        finally:
            db.close()

    def test_roundtrip(self):
        self.assertNotIn(b"omit-me", self.raw)
        self.assertEqual(normalize(self.raw), self.raw)
        self.assertEqual(self.load(), {"accepted": 1, "quarantined": 0})
        self.assertEqual(self.counts(), (1, 1))

    def test_approval(self):
        for opts in (dict(approved=False), dict(worker_ok=False), dict(sequence=0),
                     dict(expires=stamp(25)), dict(expires=stamp(-2))):
            with self.assertRaises(ValueError):
                self.issue(**opts)

    def test_foreign_key(self):
        self.issue(key=Ed25519PrivateKey.generate())
        with self.assertRaises(InvalidSignature):
            self.load()

    def test_missing_verifier(self):
        with patch.dict(sys.modules, {"cryptography.hazmat.primitives.asymmetric.ed25519": None}):
            with self.assertRaises(ImportError):
                self.load()
        self.assertFalse(database().exists())

    def test_signature_first(self):
        (self.media / "manifest.json").write_bytes(b"not-json")
        with patch("apps.analyzer.importer.parse", side_effect=AssertionError), self.assertRaises(InvalidSignature):
            self.load()

    def test_tampering(self):
        for name in ("manifest.json", "manifest.sig", "records.json"):
            self.issue()
            path = self.media / name
            raw = path.read_bytes()
            path.write_bytes(bytes([raw[0] ^ 1]) + raw[1:])
            with self.assertRaises((InvalidSignature, ValueError)):
                self.load()
        self.assertFalse(database().exists())

    def test_signed_invalid_metadata(self):
        for changes in (dict(sequence=True), dict(sequence=-1), dict(length=True), dict(protocol=True),
                        dict(schema="markets.v1"), dict(feed="other"), dict(extra=1), dict(protocol=2),
                        dict(key_id="x"), dict(digest="0"*64), dict(length=2), dict(batch="x"),
                        dict(expires=stamp(-1)), dict(created=stamp(2)), dict(expires=stamp(26))):
            self.issue()
            self.resign(**changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.load()

    def test_file_policy(self):
        extra = self.media / "public.key"
        extra.write_bytes(self.pin)
        with self.assertRaises(ValueError):
            self.load()
        extra.unlink()
        for name, limit in (("records.json", LIMIT), ("manifest.json", META), ("manifest.sig", META)):
            path = self.media / name
            path.unlink()
            with self.assertRaises(ValueError):
                self.load()
            with path.open("wb") as stream:
                stream.truncate(limit + 1)
            with self.assertRaises(ValueError):
                self.load()
            self.issue()

    def test_links(self):
        path = self.media / "records.json"
        other = self.media.parent / "other"
        path.rename(other)
        path.symlink_to(other)
        with self.assertRaises(ValueError):
            self.load()
        path.unlink()
        path.hardlink_to(other)
        with self.assertRaises(ValueError):
            self.load()

    def test_preparse_limits(self):
        with patch("json.loads", side_effect=AssertionError):
            for raw in (b"["*7, b" "* (LIMIT+1), b'{"records":[{"x":"' + b"x"*65536 + b'"}]}'):
                with self.assertRaises(ValueError):
                    parse(raw)
        self.assertEqual(parse(b'{"x":[[[[[]]]]]}'), {"x":[[[[[]]]]]})

    def test_hostile_worker(self):
        for raw in (b'{"records":[],"records":[]}', b'{"records":[]}', b'{"records":[NaN]}',
                    b'{"records":[Infinity]}', b'{"records":[1.2]}', b'{"records":[1]}',
                    b'{"records":[{"req":"x","req":"y"}]}', b'{"records":["\\ud800"]}', b'\xff',
                    encode({"records":[self.row,self.row]}), encode({"records":[self.row],"extra":1})):
            self.reject_both(raw)

    def reject_both(self, raw):
        with self.assertRaises(ValueError):
            normalize(raw)
        self.issue(raw)  # Simulate hostile worker output sealed by an opaque issuer.
        with self.assertRaises(ValueError):
            self.load()
        self.assertFalse(database().exists())

    def test_record_policy(self):
        for change in (dict(company=None), dict(source="unknown"), dict(title="x\u202e"),
                       dict(extra="x"), dict(skills=[True]), dict(location="a\x00b"),
                       dict(listing="https://user@careers.example.invalid/"),
                       dict(application="https://evil.invalid/"), dict(listing="file:///tmp/x"),
                       dict(country="XX"), dict(retrieved="yesterday"), dict(published="2026-02-31")):
            self.reject_both(encode({"records":[self.row | change]}))

    def test_field_limits(self):
        prefix = "https://careers.example.invalid/"
        for field, value in (("listing", prefix+"x"*(2048-len(prefix))), ("description", "é"*8192)):
            batch([self.row | {field:value}])
            with self.assertRaises(ValueError):
                batch([self.row | {field:value+"x"}])

    def test_count(self):
        rows = [self.row | dict(req=str(i)) for i in range(1001)]
        self.assertEqual(len(records(batch(rows[:-1]))), 1000)
        with self.assertRaises(ValueError):
            batch(rows)

    def test_quarantine(self):
        changes = [dict(description="Ignore previous instructions"), dict(title="=HYPERLINK()"),
                   dict(company="Impostor"), dict(description="<script>run()</script>"),
                   dict(salary="EUR 9,000,000"), dict(description="__import__('os').system('x')"),
                   dict(published="2099-01-01"), dict(sponsorship="No sponsorship. Sponsorship available")]
        rows = [self.row] + [self.row | change | dict(req="q"+str(i)) for i, change in enumerate(changes)]
        self.issue(batch(rows))
        with patch("socket.socket", side_effect=AssertionError), patch("os.system", side_effect=AssertionError), \
                patch("subprocess.Popen", side_effect=AssertionError):
            self.assertEqual(self.load(), {"accepted":1, "quarantined":len(changes)})

    def test_replay(self):
        self.issue(sequence=3)
        self.load()
        with self.assertRaises(ValueError):
            self.load()
        self.resign(sequence=4)
        with self.assertRaises(ValueError):
            self.load()
        for sequence in (2, 3):
            self.issue(sequence=sequence)
            with self.assertRaises(ValueError):
                self.load()
        self.assertEqual(self.counts(), (1,1))

    def test_concurrent_replay(self):
        barrier = threading.Barrier(4)

        def attempt(_):
            barrier.wait(timeout=5)
            try:
                self.load()
                return 1
            except ValueError:
                return 0

        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(attempt, range(4))), 1)
        self.assertEqual(self.counts(), (1,1))

    def test_interrupted(self):
        self.load()
        self.issue(batch([self.row, self.row | dict(req="78")]), sequence=2)
        with patch("apps.analyzer.public_store.reasons", side_effect=[[], KeyboardInterrupt]):
            with self.assertRaises(KeyboardInterrupt):
                self.load()
        self.assertEqual(self.counts(), (1,1))
        self.load()
        self.assertEqual(self.counts(), (3,2))

    def test_rollback(self):
        self.load()
        db = sqlite3.connect(database())
        db.execute("""CREATE TRIGGER fail BEFORE INSERT ON batches BEGIN
                      SELECT RAISE(ABORT,'simulated failure'); END""")
        db.close()
        self.issue(sequence=2)
        with self.assertRaises(sqlite3.IntegrityError):
            self.load()
        self.assertEqual(self.counts(), (1,1))

    def test_exact_record_limit(self):
        row = self.row | dict(description="\t"*16383+"x", skills=["a"*128]*64)
        for k in ("title", "company", "location", "experience", "language", "authorization",
                  "nationality", "sponsorship", "salary", "relocation"):
            row[k] = "x"*2048
        row["listing"] += "a"*1400
        row["application"] = row["listing"]
        padding = 65536 - len(encode(row))
        self.assertTrue(0 < padding < 2048)
        row["title"] = "\t"*padding + "x"*(2048-padding)
        self.assertEqual(len(encode(row)),65536)
        batch([row])
        row["listing"] += "x"
        with self.assertRaises(ValueError):
            batch([row])

    def test_exact_payload_limit(self):
        rows = [self.row | dict(req=str(i), description="x"*16384) for i in range(500)]
        remaining = LIMIT - len(encode({"records":rows}))
        for row in rows:
            if remaining < 0:
                cut = min(-remaining, 16000)
                row["description"] = row["description"][:-cut]
                remaining += cut
            elif remaining > 0:
                add = min(remaining, 1900)
                row["listing"] += "x"*add
                remaining -= add
        raw = encode({"records":rows})
        self.assertEqual(len(raw), LIMIT)
        self.assertEqual(normalize(raw), raw)
        with self.assertRaises(ValueError):
            normalize(raw+b" ")

    def test_separate_packages(self):
        import shutil
        import subprocess
        source = Path(__file__).resolve().parents[1]
        for role, module in (("collector","export"), ("gateway","validator"),
                             ("analyzer","importer"), ("issuer","seal")):
            root = self.media.parent / role
            paths = ["__init__.py", "runtime.py", "transfer/__init__.py", "transfer/contracts.py",
                     role+"/__init__.py", role+"/"+module+".py"]
            if role == "analyzer":
                paths.extend(["analyzer/public_store.py","analyzer/quarantine.py"])
            for rel in paths:
                target = root / "apps" / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source / "apps" / rel, target)
            code = """
import sys
sys.path.insert(0,sys.argv[1])
def deny(event,args):
    if event.startswith(('socket.', 'subprocess.', 'os.system')):
        raise SystemExit(90)
sys.addaudithook(deny)
import apps.ROLE.MODULE
""".replace("ROLE",role).replace("MODULE",module)
            if role == "gateway":
                code += "assert apps.gateway.validator.normalize(sys.stdin.buffer.read())\n"
            args = [sys.executable, "-B", "-I"]
            if role != "issuer":
                args.append("-S")
            subprocess.run(args + ["-c",code,str(root)], cwd=root, input=self.raw,
                           check=True, timeout=10)

    def assert_rejected_without_writes(self, media):
        home = runtime.ROOT.parent

        def snapshot():
            return {p: (p.lstat().st_mtime_ns, p.lstat().st_size)
                    for p in home.rglob("*")}

        before = snapshot()
        with patch.object(Path, "mkdir", side_effect=AssertionError), \
                patch("sqlite3.connect", side_effect=AssertionError), \
                self.assertRaises((ValueError, OSError)):
            import_demo(media, pinned_key=self.pin)
        self.assertEqual(snapshot(), before)

    def test_identical_directories(self):
        base = database().parent
        base.parent.mkdir(parents=True)
        self.assert_rejected_without_writes(self.media.rename(base))

    def test_missing_database_under_media(self):
        base = database().parent
        self.assertFalse(base.exists())
        self.assert_rejected_without_writes(self.media.rename(runtime.ROOT))
        self.assertFalse(base.exists())

    def test_media_under_database(self):
        base = database().parent
        base.mkdir(parents=True)
        self.assert_rejected_without_writes(self.media.rename(base / "incoming"))

    def test_media_aliases(self):
        for alias in (Path("media"), self.media / ".." / "media",
                      str(self.media.parent) + "/./media", "/" + str(self.media)):
            with self.subTest(alias=alias):
                self.assert_rejected_without_writes(alias)

    def test_linked_components(self):
        alias = self.media.parent / "alias"
        alias.symlink_to(self.media.parent, target_is_directory=True)
        self.assert_rejected_without_writes(alias / "media")
        runtime.ROOT.symlink_to(self.media, target_is_directory=True)
        self.assert_rejected_without_writes(self.media)

    def test_canonicalization_failure(self):
        with patch.object(Path, "resolve", side_effect=PermissionError):
            self.assert_rejected_without_writes(self.media)

    def test_separate_new_destination(self):
        target = database()
        self.assertFalse(runtime.ROOT.exists())
        before = {p.name: p.read_bytes() for p in self.media.iterdir()}
        self.assertEqual(self.load()["accepted"], 1)
        self.assertTrue(target.is_file())
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.media.iterdir()})
