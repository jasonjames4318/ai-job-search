"""Static template checks and simulated kernel evidence. No policy loading."""
from configparser import ConfigParser
import json
import os
from types import SimpleNamespace
from pathlib import Path
import unittest

from apps.gateway.validator import normalize
from deployment.linux import demo

BASE = Path(__file__).resolve().parents[1] / "deployment/linux"
ROLES = {"collector": 860, "analyzer": 861, "validator": 862}


def unit(role):
    cfg = ConfigParser(interpolation=None, strict=False)
    text = (BASE / f"systemd/career-{role}.service.in").read_text()
    cfg.read_string(text)
    return cfg, text


def evidence(role):
    uid = ROLES[role]
    root = "/opt/career-app/" + role
    status = "NoNewPrivs: 1\nSeccomp: 2\n" + "".join(
        f"Cap{k}: 0000\n" for k in ("Eff", "Inh", "Prm", "Bnd", "Amb"))
    mounts = ("9 8 8:1 / / rw - ext4 /dev/mock rw\n"
              f"1 9 8:1 {root} {root} ro - ext4 /dev/mock rw\n"
              f"2 1 0:2 / {root}/.job-private/components/{role} rw,nodev,nosuid,noexec - tmpfs tmpfs rw\n")
    return dict(role=role, uid=uid, gid=uid, groups=[uid],
                label=f"career-{role} (enforce)", status=status, mounts=mounts)


class LinuxTemplates(unittest.TestCase):
    def test_accounts(self):
        self.assertEqual(demo.IDS, ROLES)
        for role, uid in ROLES.items():
            name = "career-" + role
            text = (BASE / f"sysusers/{name}.conf.in").read_text()
            self.assertEqual(text, f'u {name} {uid} "Synthetic {role}" /nonexistent /usr/sbin/nologin\n')
            service = unit(role)[0]["Service"]
            self.assertEqual(service["User"], name)
            self.assertEqual(service["Group"], name)
            self.assertNotIn("SupplementaryGroups", service)

    def test_inactive_and_fixed_entry(self):
        for role in ROLES:
            cfg, raw = unit(role)
            self.assertEqual(set(cfg.sections()), {"Unit","Service"})
            self.assertEqual(cfg["Unit"]["AssertSecurity"], "apparmor")
            self.assertEqual(cfg["Unit"]["RefuseManualStart"], "yes")
            s = cfg["Service"]
            self.assertEqual(s["AppArmorProfile"], "career-" + role)
            self.assertEqual(s["ExecStart"], f"/usr/bin/python3 -I -S -B /opt/career-app/{role}/demo.py {role}")
            self.assertEqual([x.split("=")[0] for x in raw.splitlines() if x.startswith("Exec")], ["ExecStart"])
            self.assertEqual(s["Restart"], "no")
            for key in ("StandardInput","StandardOutput","StandardError"):
                self.assertEqual(s[key], "null")

    def test_service_restrictions(self):
        for role in ROLES:
            cfg, raw = unit(role)
            service = cfg["Service"]
            for key in ("PrivateNetwork","PrivateMounts","PrivateDevices","PrivateIPC",
                        "ProtectHome","ProtectKernelTunables","ProtectKernelModules",
                        "ProtectControlGroups","NoNewPrivileges","RestrictNamespaces",
                        "RestrictSUIDSGID","MemoryDenyWriteExecute"):
                self.assertEqual(service[key], "yes")
            for k, v in dict(ProtectSystem="strict", UMask="0077", CapabilityBoundingSet="",
                             AmbientCapabilities="", IPAddressDeny="any", RestrictAddressFamilies="none",
                             MemoryMax="256M", MemorySwapMax="0", TimeoutStartSec="30s",
                             TimeoutStartFailureMode="kill", LimitCORE="0").items():
                self.assertEqual(service[k], v)
            self.assertIn("SystemCallFilter=@system-service\n", raw)
            self.assertIn("SystemCallFilter=~@mount @privileged @network-io", raw)
            self.assertNotRegex(raw, r"(?m)^(ReadWritePaths|BindPaths|IPAddressAllow|EnvironmentFile)=")

    def test_storage(self):
        policy = json.loads((BASE / "permissions.json").read_text())
        self.assertIs(policy["active"], False)
        for path, owner, mode, kind in policy["directories"]:
            self.assertFalse(int(mode, 8) & 0o022)
            if path in ("/usr", "/opt/career-app", "/etc/career-app"):
                self.assertEqual((owner,kind), ("root:root","ro"))
            if path.startswith("/var/lib/"):
                self.assertEqual((mode,kind), ("0700","reserved"))
            if path.startswith("/mnt/"):
                self.assertEqual((owner,kind), ("root:career-importer","ro,nodev,nosuid,noexec"))
        for role, uid in ROLES.items():
            s = unit(role)[0]["Service"]
            root = "/opt/career-app/" + role
            self.assertEqual(s["BindReadOnlyPaths"], root)
            self.assertEqual(s["TemporaryFileSystem"], root + "/.job-private/components/" + role +
                             f":rw,nodev,nosuid,noexec,size=32M,mode=0700,uid={uid},gid={uid}")
            self.assertTrue({"/var/lib","/mnt","/media","/tmp"} <= set(s["InaccessiblePaths"].split()))

    def test_apparmor_allowlists(self):
        for role in ROLES:
            text = (BASE / f"apparmor/career-{role}.in").read_text()
            self.assertIn(f"profile career-{role} {{", text)
            for rule in ("deny network,", "deny capability,", "deny mount,", "deny ptrace,", "deny /** x,"):
                self.assertIn(rule, text)
            self.assertNotRegex(text, r"complain|/home/|/root/|/mnt/|/var/lib/|/issuer/|/importer.py|/bin/sh|/bin/bash")
            slot = f"owner /opt/career-app/{role}/.job-private/components/{role}/"
            writes = []
            for line in text.splitlines():
                rule = line.strip()
                if not rule.startswith(("/", "owner /")):
                    continue
                path, mode = rule.removeprefix("owner ").split()
                self.assertIn(mode, {"r,", "mr,", "rw,"})
                if mode == "rw,":
                    writes.append(rule)
                if path.startswith("/opt/career-app/") and path != "/opt/career-app/":
                    self.assertTrue(path.startswith(f"/opt/career-app/{role}/"))
            self.assertEqual(writes, [slot+" rw,", slot+"** rw,"])
            if role != "collector":
                self.assertNotIn("/tools/",text)
            if role == "analyzer":
                self.assertNotIn("/transfer/",text)

    def test_synthetic_validator(self):
        raw = (BASE / "validator.json").read_bytes()
        self.assertTrue(raw.endswith(b"\n"))
        self.assertEqual(normalize(raw[:-1]),raw[:-1])

    def test_positive_mock(self):
        for role in ROLES:
            root, slot, device = demo.verify(**evidence(role))
            self.assertEqual(device, (0, 2))
            self.assertEqual(slot, root / ".job-private/components" / role)

    def test_missing_prerequisites(self):
        e = evidence("analyzer")
        for change in (dict(uid=0),dict(gid=0),dict(groups=[861,27]),dict(label="unconfined"),
                       dict(label="career-analyzer (complain)"),dict(label="career-collector (enforce)"),
                       dict(status=""),dict(status=e["status"].replace("Privs: 1","Privs: 0")),
                       dict(status=e["status"].replace("Seccomp: 2","Seccomp: 0")),
                       dict(status=e["status"].replace("0000","0001"))):
            with self.subTest(change=change), self.assertRaises((ValueError, KeyError)):
                demo.verify(**(e | change))

    def test_full_namespace(self):
        for role in ROLES:
            e = evidence(role)
            other = "3 9 0:4 / /outside\\040area rw - tmpfs tmpfs rw\n"
            m = other + e["mounts"]
            root, slot, dev = demo.verify(**(e | dict(mounts=m)))
            self.assertEqual(dev, (0, 2))
            self.assertEqual(slot, root / ".job-private/components" / role)
            demo.check_device(SimpleNamespace(st_dev=os.makedev(*dev)), dev)
            with self.assertRaises(ValueError):
                demo.check_device(SimpleNamespace(st_dev=os.makedev(0, 4)), dev)

    def test_replaced_mount(self):
        for role in ROLES:
            original = evidence(role)["mounts"].encode()
            info = SimpleNamespace(st_dev=os.makedev(0, 2), st_ino=1)
            demo.recheck(original, original, info, info)
            with self.assertRaises(ValueError):
                demo.recheck(original, original.replace(b"2 1 0:2", b"42 1 0:2"), info, info)
            with self.assertRaises(ValueError):
                demo.recheck(original, original, info, SimpleNamespace(st_dev=info.st_dev, st_ino=2))

    def test_untrusted_mounts(self):
        for role in ROLES:
            e = evidence(role)
            m = e["mounts"]
            slot = f"/opt/career-app/{role}/.job-private/components/{role}"
            alias = "3 9 0:2 / /srv/shared rw,nosuid,nodev,noexec - tmpfs tmpfs rw\n"
            cases = {
                "empty": "", "truncated": m[:-1], "missing-root": m.split("\n",1)[1],
                "missing-slot": m.split("2 1 0:2")[0],
                "code-rw": m.replace(" ro -", " rw -"),
                "root-bind": m.replace("0:2 / ", "0:2 /other-workload "),
                "outside": m + alias, "outside-first": alias + m,
                "renamed-source": m + alias.replace("tmpfs tmpfs","tmpfs unrelated"),
                "subtree-alias": m + alias.replace("0:2 / ", "0:2 /nested "),
                "wrong-kind": m.replace("tmpfs","ext4"),
                "wrong-source": m.replace("tmpfs tmpfs","tmpfs another"),
                "different-slot": m.replace(slot,slot+"-other"),
                "unknown-parent": m.replace("2 1 ", "2 77 "),
                "wrong-parent": m.replace("2 1 ", "2 9 "),
                "duplicate-id": m.replace("2 1 ", "1 1 "),
                "stacked": m + m.splitlines(keepends=True)[-1].replace("2 1 0:2","4 1 0:4"),
                "malformed-outside": m+"invalid\n",
                "noncanonical": m.replace("0:2 ", "0:02 "),
                "bad-escape": m.replace("0:2 / ", "0:2 /\\999 "),
                "unknown-id": m.replace("0:2 ", "0:0 "),
                "super-ro": m.replace("tmpfs rw","tmpfs ro"),
                "conflicting": m.replace("rw,nodev","rw,ro,nodev"),
                "new-mount": m + f"4 2 0:4 / {slot}/nested rw - tmpfs tmpfs rw\n",
                "code-overlay": m + f"4 1 0:4 / /opt/career-app/{role}/apps rw - tmpfs tmpfs rw\n",
                "original": m.replace("0:2 / ", "0:2 /other-workload ").replace(
                    "noexec -", "noexec shared:7 -") + alias,
            }
            for flag in ("nodev","nosuid","noexec"):
                cases[flag] = m.replace(","+flag,"")
            for tag in ("shared:7","master:9","propagate_from:3","unbindable","unknown:2"):
                cases[tag] = m.replace("noexec -", f"noexec {tag} -")
                cases["ancestor-"+tag] = m.replace(" ro -", f" ro {tag} -")
            for name, bad in cases.items():
                with self.subTest(role=role, scenario=name), self.assertRaises(ValueError):
                    demo.verify(**(e | dict(mounts=bad)))

    def test_isolated_payload_inventories(self):
        # Exercise only approved synthetic payloads, never the OS service.
        import shutil
        import subprocess
        import sys
        import tempfile
        bootstrap = """
import sys, runpy
sys.path.insert(0,sys.argv[1])
def deny(event, args):
    if event.startswith(('socket.', 'subprocess.', 'os.system')):
        raise SystemExit(90)
sys.addaudithook(deny)
role = sys.argv[2]
if role == 'validator':
    from apps.gateway.validator import normalize
    with open('config/validator.json','rb') as f:
        raw = f.read()[:-1]
    if normalize(raw) != raw:
        raise SystemExit(91)
else:
    sys.argv = ['demo', '--demo' if role == 'analyzer' else '--offline']
    runpy.run_module('apps.' + role, run_name='__main__')
"""
        for role in ROLES:
            profile = (BASE / f"apparmor/career-{role}.in").read_text()
            prefix = f"/opt/career-app/{role}/"
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp).resolve()
                for rule in profile.splitlines():
                    path = rule.strip().split()[0]
                    if not path.startswith(prefix) or path.endswith("/"):
                        continue
                    rel = path[len(prefix):]
                    self.assertNotIn("..",Path(rel).parts)
                    self.assertFalse(Path(rel).is_absolute())
                    src = {"demo.py": BASE/"demo.py", "config/validator.json": BASE/"validator.json"}.get(
                        rel, BASE.parents[1] / rel)
                    dest = root/rel
                    dest.parent.mkdir(parents=True,exist_ok=True)
                    shutil.copyfile(src,dest)
                result = subprocess.run([sys.executable,"-I","-B","-S","-c",bootstrap,str(root),role],
                                        cwd=root,env={},timeout=10,capture_output=True)
                self.assertEqual(result.returncode,0,result.stderr)
                if role != "validator":
                    self.assertTrue(json.loads(result.stdout)["synthetic"])
