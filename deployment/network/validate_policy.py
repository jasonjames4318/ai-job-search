"""Static checks only. No host discovery, network I/O, command runner or apply mode."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

from apps.runtime import checked, unique
from deployment.hyperv import plan as hyperv

ROOT = Path(__file__).absolute().parent
# Reviewed bytes, including otherwise unmodeled extensions. Never auto-refresh.
PINS = {
    "topology.json": "ef1e4121ceca672d879f63b53c8ce60a2dc0c3afcb7ce2d4913daa16933cf05a",
    "firewall-policy.json": "2f03adf60c562500d3def95ef5bbb939d8c5335e17ea763182da934f32b91a7a",
    "hyperv/network-plan.json": "fd511202c5b10c90542b20498cc29b00683d91db827cb990820b6a8576d0c912",
    "nftables/collector.nft.in": "fdb7391aee9ca27f4c47f55e8061b98f774199732ecdc349d07b114b782d4d50",
    "nftables/proxy.nft.in": "00a98dac808cb073d0db196cd83baeae11ef9c1120e7ef540d64886395936d87",
}
LIMIT = 65536
EMPTY = {r: [] for r in ("Collector", "Proxy", "Analyzer", "Validator")}
STAGES = {
    32: [["Proxy", "Collector", "Analyzer"], ["Analyzer", "Validator"], ["Analyzer"]],
    24: [["Proxy", "Collector"], ["Analyzer", "Validator"], ["Analyzer"]],
    16: [["Proxy", "Collector"], ["Validator"], ["Analyzer"]],
}
# Guest peak, combined usage ceiling, physical headroom (GiB).
BUDGET = {32: (16, 30, 2), 24: (10, 20, 4), 16: (5, 13, 3)}


def require(condition):
    if not condition:
        raise ValueError("network review blocked")


def decode(raw):
    require(len(raw) <= LIMIT)
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique)


def load_bundle(directory=ROOT):
    documents = {}
    for name, digest in PINS.items():
        path = checked(directory / name)
        require(path.is_file())
        with path.open("rb") as stream:
            raw = stream.read(LIMIT + 1)
        require(len(raw) <= LIMIT and sha256(raw).hexdigest() == digest)
        if name.endswith(".json"):
            documents[name] = decode(raw)
    return documents


def check_model(documents):
    topology = documents["topology.json"]
    policy = documents["firewall-policy.json"]
    switch = documents["hyperv/network-plan.json"]
    require(topology["active"] is False and topology["production"] is False)
    require(topology["adapterInventory"] == EMPTY)
    require(topology["routes"] == topology["dnsServers"] == [])
    require(topology["forwarding"] is False and topology["nat"] is False)
    future = topology["futureOnly"]
    require(future["Analyzer"] == future["Validator"] == [])
    require(future["Collector"] == ["private-workload"])
    require(future["private-workload"]["defaultGateway"] is None)
    require(future["private-workload"]["peers"] == ["Collector", "Proxy"])
    require(future["filtered-transit"]["peers"] == ["Proxy", "independent-egress-filter"])
    require(switch["mode"] == "dry-run" and switch["automaticStart"] is False)
    require(switch["switches"] == switch["attachments"] == switch["hostChanges"] == [])
    ports = switch["futurePortRequirements"]
    require(ports["workloadSwitch"] == "Private" and ports["layer2Default"] == "drop")
    require(ports["managementOSAdapter"] is False and ports["defaultSwitch"] is False)
    require(all(v is False for k, v in ports.items() if k.startswith(("allow", "bridge"))))
    require(ports["dhcpGuard"] is True and ports["routerGuard"] is True)
    require(policy["mode"] == "disconnected" and policy["exceptions"] == [])
    require(policy["families"] == ["ipv4", "ipv6"])
    require(policy["default"] == dict(input="drop", output="drop", forward="drop"))
    require(all(policy[k] is False for k in ("allowEstablished", "allowDirectDNS", "allowIPv6")))
    controls = policy["independentControls"]
    require(controls["permit"] == "none" and controls["trustGuest"] is False)
    require(controls["requireOutsideBothGuests"] == ["portFilter", "upstreamDeny", "independentCutoff"])
    require(controls["emergencyDeadlineSeconds"] == 10)
    return policy


def check_schedule(host, profile, result):
    peak, ceiling, margin = BUDGET[profile]
    require(result["mode"] == "dry-run" and result["deploymentAuthorized"] is False)
    require(result["production"] is False and result["minimumFreeGiB"] == margin)
    vms = result["vms"]
    require(set(vms) == set(EMPTY))
    for vm in vms.values():
        require(vm["networkAdapters"] == [] and vm["State"] == "Off")
        require(vm["AutomaticStartAction"] == "Nothing" and vm["DynamicMemoryEnabled"] is False)
    used = host["usableMiB"] - host["freeMiB"] + host["startupOverheadMiB"]
    previous = []
    peaks = []
    for group, step in zip(STAGES[profile], result["transitions"], strict=True):
        require(group == step["running"])
        require(step["stop"] == [r for r in previous if r not in group])
        require(step["start"] == [r for r in group if r not in previous])
        require(step["sealBeforeStop"] is ("Collector" in previous))
        require(step["discardValidator"] is ("Validator" in previous))
        require(step["requireReleasedMemoryAndFreshPreflight"] is True)
        size = sum(vms[r]["MemoryStartupBytes"] for r in group)
        require(size == step["guestMiB"] * 2**20)
        require(used + step["guestMiB"] <= ceiling * 1024)
        require(host["usableMiB"] - used - step["guestMiB"] >= margin * 1024)
        peaks.append(step["guestMiB"])
        previous = group
    require(result["finalStop"] == previous and max(peaks) == peak * 1024)
    return peaks


def review(host, profile, state="startup", directory=ROOT):
    policy = check_model(load_bundle(directory))
    require(state in policy["closedStates"])
    planned = hyperv.plan(host, profile)
    peaks = check_schedule(host, profile, planned)
    return dict(mode="static-only", state=state, guestMiB=peaks,
                networkAuthorized=False, production=False, releaseAuthorized=False,
                independentEnforcement="UNVERIFIED",
                requiredActions=policy["independentControls"]["failureAction"])


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--profile", required=True, choices=BUDGET, type=int)
    parser.add_argument("--state", default="startup")
    args = parser.parse_args()
    try:
        request = decode(sys.stdin.buffer.read(LIMIT + 1))
        require(type(request) is dict and set(request) == {"host"})
        result = review(request["host"], args.profile, args.state)
    except (ValueError, KeyError, TypeError, RecursionError, OSError):
        parser.error("blocked: invalid synthetic inventory or policy drift; remain disconnected")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
