"""Synthetic inventories only. Never invoke PowerShell or a hypervisor."""
import json
from pathlib import Path
import re
import subprocess
import sys
import unittest
from uuid import UUID

from deployment.hyperv import plan as p

DIR = Path(__file__).resolve().parents[1] / "deployment/hyperv"


def fixture(size=32):
    host = json.loads((DIR / "synthetic.json").read_text())["host"]
    host.update(usableMiB=size*1024, freeMiB=(size-p.PROFILES[size][0]+1)*1024)
    return host


def inventory():
    owner = str(UUID(int=100))
    ids = {role: str(UUID(int=i)) for i, role in enumerate(p.ROLES, 1)}
    state = {ids[r]: dict(deployment=owner, createdHere=True, exclusive=True, vm=vm)
             for r, vm in p.templates(32, False).items()}
    return dict(deployment=owner, ledger=ids, observed=state)


class HyperV(unittest.TestCase):
    def test_schedules(self):
        for size, peaks, free in [(32,[16,12,10],2),(24,[5,10,8],4),(16,[4,2,5],3)]:
            result = p.plan(fixture(size), size)
            steps = result["transitions"]
            self.assertEqual([x["guestMiB"] for x in steps], [n*1024 for n in peaks])
            self.assertEqual(result["minimumFreeGiB"], free)
            self.assertTrue(steps[1]["sealBeforeStop"])
            self.assertTrue(steps[2]["discardValidator"])
            current = set()
            for step in steps:
                self.assertTrue(step["requireReleasedMemoryAndFreshPreflight"])
                current.difference_update(step["stop"])
                current.update(step["start"])
                self.assertEqual(current, set(step["running"]))
                self.assertFalse({"Collector","Validator"} <= current)
            self.assertEqual(result["finalStop"], ["Analyzer"])

    def test_external_broker(self):
        for size in p.PROFILES:
            host = fixture(size)
            with self.assertRaises(ValueError):
                p.plan(host, size, True)
            host["externalBrokerVerified"] = True
            result = p.plan(host, size, True)
            self.assertNotIn("Proxy", result["vms"])
            self.assertEqual(result["transitions"][0]["start"][0], "Collector")

    def test_block_incomplete_or_false_prerequisites(self):
        for key in fixture():
            h = fixture()
            del h[key]
            with self.assertRaises(ValueError):
                p.plan(h,32)
        for key in p.REQUIRED:
            for bad in (False, None, 1, "true"):
                with self.assertRaises(ValueError):
                    p.plan(fixture() | {key:bad},32)

    def test_capacity_edges(self):
        for size in p.PROFILES:
            h = fixture(size)
            for change in (dict(freeMiB=h["freeMiB"]-1), dict(usableMiB=size*1024-1),
                           dict(freeMiB=size*1024+1), dict(startupOverheadMiB=0),
                           dict(logicalProcessors=3), dict(diskFreeGiB=199),
                           dict(reservedNameCollisions=1), dict(freeMiB=True),
                           dict(mode="observations-only"), dict(apply=True)):
                with self.assertRaises(ValueError):
                    p.plan(h | change,size)
        for size in (8,20,32.0):
            with self.assertRaises(ValueError):
                p.plan(fixture(),size)

    def test_locked_templates(self):
        for size in p.PROFILES:
            result = p.plan(fixture(size),size)
            self.assertFalse(result["production"] or result["deploymentAuthorized"])
            for role, vm in result["vms"].items():
                self.assertEqual(vm["State"],"Off")
                self.assertTrue(vm["SecureBoot"])
                self.assertEqual(vm["Generation"],2)
                self.assertEqual(vm["AutomaticStartAction"],"Nothing")
                self.assertEqual(vm["disposable"],role=="Validator")
                for key in ("networkAdapters","redirectedDevices","sharedFolders","integrationServices",
                            "attachedMedia","hostSockets","passthrough"):
                    self.assertEqual(vm[key],[])
                for key in ("enhancedSession","clipboard","DynamicMemoryEnabled",
                            "AutomaticCheckpointsEnabled","nestedVirtualization"):
                    self.assertIs(vm[key],False)

    def test_configuration_review(self):
        inv = inventory()
        result = p.plan(fixture(),32,inventory=inv)
        self.assertEqual(len(result["matchingSyntheticVMs"]),4)
        self.assertNotIn("rollbackReviewOnly",result)
        del inv["observed"][inv["ledger"].pop("Validator")]
        with self.assertRaises(ValueError):
            p.plan(fixture(),32,inventory=inv)

    def test_scoped_rollback(self):
        inv = inventory()
        items = p.plan(fixture(),32,inventory=inv,rollback_review=True)["rollbackReviewOnly"]
        self.assertEqual({i["vmId"] for i in items},set(inv["ledger"].values()))
        self.assertTrue(all(i["retainDisks"] and i["separateApprovalRequired"] for i in items))
        uid = inv["ledger"].pop("Validator")
        del inv["observed"][uid]
        self.assertEqual(len(p.plan(fixture(),32,inventory=inv,rollback_review=True)["rollbackReviewOnly"]),3)

    def test_drift(self):
        for change in (dict(State="Running"),dict(networkAdapters=["default"]),
                       dict(clipboard=0),dict(Name="Other"),dict(sharedFolders=["x"]),
                       dict(AutomaticStartAction="Start"),dict(attachedMedia=["x"])):
            inv = inventory()
            inv["observed"][inv["ledger"]["Analyzer"]]["vm"].update(change)
            with self.assertRaises(ValueError):
                p.plan(fixture(),32,inventory=inv)

    def test_unknown_ownership(self):
        for case in range(6):
            inv = inventory()
            state = inv["observed"][inv["ledger"]["Collector"]]
            if case == 0:
                state["deployment"] = "foreign"
            elif case == 1:
                state["exclusive"] = False
            elif case == 2:
                state["createdHere"] = False
            elif case == 3:
                inv["ledger"]["Validator"] = inv["ledger"]["Analyzer"]
            elif case == 4:
                inv["observed"]["extra"] = state
            else:
                inv["ledger"] = {}
            with self.assertRaises(ValueError):
                p.plan(fixture(),32,inventory=inv)

    def test_cli(self):
        def run(raw,*args):
            return subprocess.run([sys.executable,"-I","-B",str(DIR/"plan.py"),"--profile","32",*args],
                                  input=raw,capture_output=True,timeout=5)
        raw = (DIR/"synthetic.json").read_bytes()
        self.assertEqual(json.loads(run(raw).stdout)["mode"],"dry-run")
        review = json.dumps(dict(host=fixture(),inventory=inventory())).encode()
        self.assertIn("matchingSyntheticVMs",json.loads(run(review,"--inspect-config").stdout))
        self.assertIn("rollbackReviewOnly",json.loads(run(review,"--rollback-review").stdout))
        for data,args in ((raw,["--apply"]),(raw,["--rollback-review"]),(review,[]),
                          (raw.replace(b'"mode":',b'"mode":"x","mode":'),[]),(b" "*65537,[])):
            result = run(data,*args)
            self.assertEqual(result.returncode,2)
            self.assertFalse(result.stdout)

    def test_inspector_static_only(self):
        script = (DIR/"Test-HostCompatibility.ps1").read_text()
        self.assertLess(script.index("if (-not $Inspect)"),script.index("Get-CimInstance"))
        self.assertLess(script.index("-not $AuthorizeElevatedRead"),script.index("Get-CimInstance"))
        self.assertNotRegex(script,r"(?i)\b(?:new|set|start|stop|remove|enable|disable|invoke|restart|add)-\w")
        self.assertEqual(set(re.findall(r"\bGet-[A-Za-z0-9]+",script)),
                         {"Get-CimInstance","Get-VMHost","Get-Service","Get-VM"})

    def test_security_provider_projections(self):
        script = (DIR/"Test-HostCompatibility.ps1").read_text()
        self.assertNotRegex(script, r"(?i)Get-Tpm|Get-BitLockerVolume|OwnerAuth|RecoveryPassword|KeyProtector|Get-WmiObject|Invoke-CimMethod|SELECT\s+\*")
        lines = [line.strip() for line in script.splitlines()
                 if re.search(r"(?i)MicrosoftTpm|MicrosoftVolumeEncryption|Win32_Tpm|Win32_EncryptableVolume", line)]
        self.assertEqual(lines, [
            r"""$chips = @(Get-CimInstance -Namespace 'root\CIMV2\Security\MicrosoftTpm' -Query 'SELECT IsEnabled_InitialValue, IsActivated_InitialValue FROM Win32_Tpm' -ErrorAction Stop)""",
            r"""$volumes = @(Get-CimInstance -Namespace 'root\CIMV2\Security\MicrosoftVolumeEncryption' -Query "SELECT ProtectionStatus, ConversionStatus FROM Win32_EncryptableVolume WHERE DriveLetter='$($VolumeLetter):'" -ErrorAction Stop)""",
        ])
        self.assertLess(script.index(r"$VolumeLetter -cnotmatch '\A[A-Za-z]\z'"), script.index("Get-CimInstance"))

    def test_security_provider_unknown(self):
        script = (DIR/"Test-HostCompatibility.ps1").read_text()
        for guard in ("$chips.Count -eq 1", "$volumes.Count -eq 1",
                      "IsEnabled_InitialValue -is [bool]", "IsActivated_InitialValue -is [bool]",
                      "ProtectionStatus -is [uint32]", "ConversionStatus -is [uint32]",
                      "ProtectionStatus -in @(0,1)", "ConversionStatus -in @(0,1,2,3,4,5)",
                      "ProtectionStatus -eq 1 -and $volumes[0].ConversionStatus -eq 1",
                      "tpmReady = 'UNKNOWN'", "deploymentAuthorized = $false"):
            self.assertIn(guard, script)
        for field in ("$tpmInitial", "$encrypted"):
            self.assertEqual(script.count(field + " = 'UNKNOWN'"), 2)
        for field in ("tpmReady", "encrypted"):
            with self.assertRaises(ValueError):
                p.plan(fixture() | {field:"UNKNOWN"}, 32)

    def test_inspection_diagnostics(self):
        script = (DIR/"Test-HostCompatibility.ps1").read_text()
        self.assertNotRegex(script, r"(?i)Write-|Out-|Start-Transcript|\$Error\b|\.Exception|ComputerName|CimSession|Invoke-WebRequest")
        for stream in ("Verbose", "Debug", "Warning", "Information"):
            self.assertIn("$" + stream + "Preference = 'SilentlyContinue'", script)
        output = script.split("$observations = [ordered]@{")[1]
        self.assertNotRegex(output, r"(?i)\$(chips|volumes|VolumeLetter|principal)\b")
        self.assertEqual(script.count("ConvertTo-Json"), 1)
