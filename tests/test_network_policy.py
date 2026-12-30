"""Static and synthetic safety tests. No firewall, socket or hypervisor calls."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from deployment.network import validate_policy as net


def host(size=32):
    data = json.loads((net.ROOT.parent / "hyperv/synthetic.json").read_bytes())["host"]
    data.update(usableMiB=size*1024, freeMiB=(size-{32:14, 24:10, 16:8}[size]+1)*1024)
    return data


class NetworkPolicy(unittest.TestCase):
    def test_schedules(self):
        for size, stages in [(32,[16,12,10]), (24,[5,10,8]), (16,[4,2,5])]:
            result = net.review(host(size), size)
            self.assertEqual(result["guestMiB"], [n*1024 for n in stages])
            self.assertIs(result["networkAuthorized"], False)

    def test_insufficient_resources(self):
        for size in net.STAGES:
            h = host(size)
            for key in ("freeMiB","usableMiB"):
                with self.assertRaises(ValueError):
                    net.review(h | {key:h[key]-1}, size)

    def test_missing_or_untrusted_host(self):
        for key in host():
            h = host()
            del h[key]
            with self.assertRaises(ValueError):
                net.review(h,32)
        for change in (dict(mode="actual"), dict(externalBrokerVerified=True),
                       dict(ownershipChecked="yes"), dict(networkAuthorized=True),
                       dict(reservedNameCollisions=1), dict(integrationRestrictions=False)):
            with self.assertRaises(ValueError):
                net.review(host() | change,32)

    def test_all_states_closed(self):
        for state in ("boot", "startup", "shutdown", "restart", "reload", "missing", "stale",
                      "drift", "unsupported", "failure", "emergency", "validated"):
            result = net.review(host(),32,state)
            self.assertEqual(result["independentEnforcement"], "UNVERIFIED")
            self.assertEqual(result["requiredActions"], ["disconnect","block-new","terminate-existing",
                                                         "inhibit-release","require-reauthorization"])
            for name in ("networkAuthorized","production","releaseAuthorized"):
                self.assertIs(result[name],False)
        with self.assertRaises(ValueError):
            net.review(host(),32,"online")

    def test_guest_and_schedule_drift(self):
        for role in net.EMPTY:
            for field,value in (("networkAdapters",["Default Switch"]),("AutomaticStartAction","Start"),
                                ("State","Running"),("DynamicMemoryEnabled",True)):
                result = net.hyperv.plan(host(),32)
                result["vms"][role][field] = value
                with self.assertRaises(ValueError):
                    net.check_schedule(host(),32,result)
        for key,value in (("stop",[]),("sealBeforeStop",False),("running",["Collector","Validator"]),
                          ("start",[]),("requireReleasedMemoryAndFreshPreflight",False),("guestMiB",0)):
            result = net.hyperv.plan(host(),32)
            result["transitions"][1][key] = value
            with self.assertRaises(ValueError):
                net.check_schedule(host(),32,result)

    def test_forbidden_topology(self):
        for key,value in (("active",True),("production",True),("routes",["::/0"]),
                          ("routes",["0.0.0.0/0"]),("dnsServers",["resolver"]),
                          ("forwarding",True),("nat",True)):
            docs = net.load_bundle()
            docs["topology.json"][key] = value
            with self.assertRaises(ValueError):
                net.check_model(docs)
        for role in net.EMPTY:
            docs = net.load_bundle()
            docs["topology.json"]["adapterInventory"][role].append("extra")
            with self.assertRaises(ValueError):
                net.check_model(docs)

    def test_layer_two(self):
        for key in ("allowMacSpoofing","allowTrunk","allowMirroring","allowTaggedFrames",
                    "allowSriov","allowHotAdd","allowNestedSwitch","bridgeToLAN",
                    "managementOSAdapter","defaultSwitch","dhcpGuard","routerGuard"):
            docs = net.load_bundle()
            ports = docs["hyperv/network-plan.json"]["futurePortRequirements"]
            ports[key] = not ports[key]
            with self.assertRaises(ValueError):
                net.check_model(docs)

    def test_firewall_model(self):
        for key,value in (("allowEstablished",True),("allowIPv6",True),("allowDirectDNS",True),
                          ("families",["ipv4"]),("exceptions",["accept"])):
            docs = net.load_bundle()
            docs["firewall-policy.json"][key] = value
            with self.assertRaises(ValueError):
                net.check_model(docs)
        for chain in ("input","output","forward"):
            docs = net.load_bundle()
            docs["firewall-policy.json"]["default"][chain] = "accept"
            with self.assertRaises(ValueError):
                net.check_model(docs)

    def test_external_enforcement(self):
        for key,value in (("permit","live"),("trustGuest",True),("requireOutsideBothGuests",[]),
                          ("emergencyDeadlineSeconds",11)):
            docs = net.load_bundle()
            docs["firewall-policy.json"]["independentControls"][key] = value
            with self.assertRaises(ValueError):
                net.check_model(docs)

    def test_exact_drop_templates(self):
        for role in ("collector","proxy"):
            text = (net.ROOT / f"nftables/{role}.nft.in").read_text()
            tokens = " ".join(line for line in text.splitlines() if not line.startswith("#")).split()
            chains = "".join(f"chain {hook} {{ type filter hook {hook} priority filter; policy drop; }} "
                             for hook in ("input","output","forward"))
            self.assertEqual(tokens, f"table inet career_{role}_quarantine {{ {chains} }}".split())

    def test_missing_modified_or_linked_files(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            for name in net.PINS:
                target = root/name
                target.parent.mkdir(exist_ok=True,parents=True)
                shutil.copyfile(net.ROOT/name,target)
            self.assertFalse(net.review(host(),32,directory=root)["networkAuthorized"])
            for name in net.PINS:
                target = root/name
                original = target.read_bytes()
                target.unlink()
                with self.assertRaises(ValueError):
                    net.review(host(),32,directory=root)
                target.symlink_to(net.ROOT/name)
                with self.assertRaises(ValueError):
                    net.review(host(),32,directory=root)
                target.unlink()
                target.write_bytes(original+b"\n")
                with self.assertRaises(ValueError):
                    net.review(host(),32,directory=root)
                target.write_bytes(original)

    def test_cli_no_activation(self):
        raw = json.dumps({"host":host()}).encode()
        for data,args in ((raw,["--apply"]), (raw,["--state","online"]),
                          (b" "*65537,[]),(raw.replace(b'"host":',b'"host":{},"host":'),[])):
            r = subprocess.run([sys.executable,"-B","-m","deployment.network.validate_policy",
                                "--profile","32",*args],cwd=net.ROOT.parents[1],
                               input=data, capture_output=True, timeout=5)
            self.assertEqual(r.returncode,2)
            self.assertEqual(r.stdout,b"")
