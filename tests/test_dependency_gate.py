"""Synthetic file trees only. No package manager, extraction or candidate imports."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tools import dependency_gate as gate, runtime_dist

OBSERVED = Path(__file__).resolve().parents[1] / "config/runtime-dependencies.json"


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Gate(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.base = Path(work.name).resolve()
        self.manifest = self.base / "reference.json"
        self.doc = json.loads(OBSERVED.read_bytes())
        self.assertEqual(self.doc["status"], "observed")
        self.data = {}
        for group in self.doc["files"].values():
            for name in group:
                self.data[name] = ("synthetic " + name).encode()
                group[name] = digest(self.data[name])
        self.pin = self.write()

    def write(self):
        raw = json.dumps(self.doc).encode()
        self.manifest.write_bytes(raw)
        return digest(raw)

    def stage(self, role="importer"):
        root = self.base/role
        for group in self.doc["roles"][role]:
            for name in self.doc["files"][group]:
                target = root/name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(self.data[name])
        return root

    def check(self, root):
        return gate.observe(root.name, self.manifest, self.pin, root)

    def test_exact_five_roles(self):
        self.assertEqual(set(gate.ROLES), set(runtime_dist.ROLES))
        for role in gate.ROLES:
            root = self.stage(role)
            self.check(root)
            self.assertEqual(any(root.rglob("_rust*.so")), role in ("issuer", "importer"))
            self.assertEqual(any(root.rglob("sqlite3")), role == "importer")

    def test_native_closure(self):
        for role in gate.ROLES:
            names = {Path(n).name for n in gate._inventory(role, self.manifest, self.pin)}
            native = self.doc["native_needed"]
            for name in names.intersection(native):
                self.assertTrue(set(native[name]) <= names)
            self.assertEqual("_rust.abi3.so" in names, role in ("issuer", "importer"))

    def cli(self, root, pin, expected, *, env=None, extra=(), action=("observe",)):
        cmd = [sys.executable, "-I", "-S", "-B", str(Path(gate.__file__).resolve()),
               *action, root.name, str(self.manifest), pin, str(root), *extra]
        proc = subprocess.run(cmd, env=env or {}, cwd=self.base, capture_output=True,
                              stdin=subprocess.DEVNULL, timeout=10)
        self.assertEqual(proc.returncode, {"match": 3, "rejected": 1, "usage": 2}[expected])
        if expected == "usage":
            self.assertEqual(proc.stdout, b"")
        else:
            report = json.loads(proc.stdout)
            self.assertIs(report["production_authorized"], False)
            self.assertEqual(report, {"integrity": expected, "independent_authenticity": "unverified",
                                      "production_authorized": False, "authority": "unavailable"})

    def test_no_authority_even_on_valid_observation(self):
        for role in gate.ROLES:
            root = self.stage(role)
            self.assertIsNone(self.check(root))
            self.cli(root, self.pin, "match")

    def test_relabel_and_repin(self):
        root = self.stage("issuer")
        original = OBSERVED.read_bytes()
        self.assertTrue(gate._inventory("issuer", OBSERVED, digest(original)))
        for raw in (original, self.manifest.read_bytes()):
            changed = raw.replace(b'"status": "observed"', b'"status": "approved"')
            self.assertNotEqual(raw, changed)
            self.manifest.write_bytes(changed)
            with self.assertRaises(ValueError):
                gate._inventory("issuer", self.manifest, digest(changed))
            self.cli(root, digest(changed), "rejected")

    def test_rehashed_native_substitution(self):
        root = self.stage()
        name = next(n for n in self.doc["files"]["crypto"] if n.endswith("_rust.abi3.so"))
        altered = b"synthetic substitution"
        (root/name).write_bytes(altered)
        self.cli(root, self.pin, "rejected")
        self.doc["files"]["crypto"][name] = digest(altered)
        new_pin = self.write()
        self.cli(root, self.pin, "rejected")
        # A caller controlling all bytes can manufacture consistency only.
        self.cli(root, new_pin, "match")
        self.doc["status"] = "approved"
        self.cli(root, self.write(), "rejected")

    def test_no_override_or_legacy_success(self):
        root = self.stage("collector")
        self.cli(root, self.pin, "match", env={"APPROVED": "1", "PRODUCTION_AUTHORIZED": "true",
                                              "TRUSTED_SHA256": self.pin, "ALLOW_OVERRIDE": "1"})
        self.cli(root, self.pin, "usage", extra=("--approve",))
        self.cli(root, self.pin, "usage", action=("authorize",))
        self.cli(root, self.pin, "usage", action=())
        self.doc["production_authorized"] = True
        self.cli(root, self.write(), "rejected")

    def test_digest_required(self):
        for pin in (None, "", "0"*64, "x"*64):
            with self.assertRaises(ValueError):
                gate._inventory("issuer", self.manifest, pin)
        self.manifest.write_bytes(self.manifest.read_bytes()+b" ")
        with self.assertRaises(ValueError):
            gate._inventory("issuer", self.manifest, self.pin)

    def test_malformed_reference(self):
        self.manifest.unlink()
        with self.assertRaises(OSError):
            gate._inventory("issuer", self.manifest, self.pin)
        for raw in (b"{}", b"null", b"{", b'{"a":1,"a":2}', b"x"*262145):
            self.manifest.write_bytes(raw)
            with self.assertRaises(ValueError):
                gate._inventory("issuer", self.manifest, digest(raw))

    def test_policy_rejects_even_repinned_drift(self):
        for key in ("versions", "files", "roles", "requires", "platform", "schema", "status"):
            saved = self.doc.pop(key)
            with self.assertRaises(ValueError):
                gate._inventory("collector", self.manifest, self.write())
            self.doc[key] = saved
        for key in self.doc["versions"]:
            saved = self.doc["versions"][key]
            self.doc["versions"][key] = "99.99"
            with self.assertRaises(ValueError):
                gate._inventory("importer", self.manifest, self.write())
            self.doc["versions"][key] = saved
        self.doc["roles"]["validator"].append("crypto")
        with self.assertRaises(ValueError):
            gate._inventory("validator", self.manifest, self.write())
        self.doc["roles"]["validator"].pop()
        self.doc["native_needed"]["_rust.abi3.so"].append("/tmp/other.so")
        with self.assertRaises(ValueError):
            gate._inventory("issuer", self.manifest, self.write())
        self.doc["native_needed"]["_rust.abi3.so"].pop()
        self.doc["requires"]["cffi"].append("unexpected")
        with self.assertRaises(ValueError):
            gate._inventory("issuer", self.manifest, self.write())

    def test_missing_digest_and_unauthorized_paths(self):
        files = self.doc["files"]["crypto"]
        name = next(n for n in files if "_rust.abi3.so" in n)
        saved = files.pop(name)
        for key, value in [(None, None), (name, None), (name, "bad"),
                           ("../_rust.so", saved), ("/tmp/lib.so", saved),
                           ("python/lib/other.so", saved)]:
            if key:
                files[key] = value
            with self.assertRaises(ValueError):
                gate._inventory("issuer", self.manifest, self.write())
            if key:
                del files[key]

    def test_wrong_role_and_extra_files(self):
        root = self.stage("issuer")
        with self.assertRaises(ValueError):
            gate.observe("analyzer", self.manifest, self.pin, root)
        for name in ("hook.pth", "system/lib.so", "python/sitecustomize.py", "python/other.whl"):
            path = root/name
            path.write_bytes(b"synthetic")
            with self.assertRaises(ValueError):
                self.check(root)
            path.unlink()
        (root/"empty").mkdir()
        with self.assertRaises(ValueError):
            self.check(root)

    def test_modified_missing_or_substituted(self):
        root = self.stage()
        for pattern in ("python3.12", "_rust.abi3.so", "_cffi_backend*.so", "libc.so.6", "METADATA", "hashlib.py"):
            target = next(p for p in root.rglob(pattern) if p.is_file())
            data = target.read_bytes()
            target.write_bytes(data+b"x")
            with self.assertRaises(ValueError):
                self.check(root)
            target.unlink()
            with self.assertRaises(ValueError):
                self.check(root)
            target.write_bytes(data)

    def test_aliases(self):
        root = self.stage()
        target = next(root.rglob("libc.so.6"))
        other = self.base/"other"
        target.rename(other)
        for link in (target.symlink_to, target.hardlink_to):
            link(other)
            with self.assertRaises(ValueError):
                self.check(root)
            target.unlink()
        other.rename(target)
        (root/"system").rename(self.base/"system")
        (root/"system").symlink_to(self.base/"system")
        with self.assertRaises(ValueError):
            self.check(root)

    def test_no_installer_or_gate_in_roles(self):
        for role in gate.ROLES:
            for name, raw in runtime_dist.contents(role).items():
                self.assertNotIn("dependency_gate", name)
                self.assertNotIn("runtime-dependencies", name)
                if name.endswith(".py"):
                    for node in ast.walk(ast.parse(raw)):
                        if isinstance(node, ast.Import):
                            modules = [a.name for a in node.names]
                        elif isinstance(node, ast.ImportFrom):
                            modules = [node.module or ""]
                        else:
                            continue
                        for module in modules:
                            self.assertNotIn(module.split(".")[0], {
                                "pip", "ensurepip", "setuptools", "subprocess", "requests", "socket"})
                            self.assertNotIn(module, {"urllib.request", "tools.dependency_gate"})
