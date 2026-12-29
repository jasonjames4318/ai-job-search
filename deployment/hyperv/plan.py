"""Offline Hyper-V desired state. No host calls, command generation or apply mode."""
import argparse
import json
import sys
from uuid import UUID

# Windows, Collector, Analyzer, Validator, Proxy, peak, combined, minimum free (GiB).
PROFILES = {32: (14, 4, 10, 2, 2, 16, 30, 2),
            24: (10, 3, 8, 2, 2, 10, 20, 4),
            16: (8, 2, 5, 2, 2, 5, 13, 3)}
ROLES = ("Collector", "Analyzer", "Validator", "Proxy")
REQUIRED = ("windows11Candidate", "cpuFeaturesReported", "dep", "hyperV",
            "secureBoot", "tpmReady", "encrypted", "approvedImages",
            "isolatedStorage", "integrationRestrictions", "ownershipChecked")
NUMERIC = ("usableMiB", "freeMiB", "startupOverheadMiB", "diskFreeGiB",
           "logicalProcessors", "reservedNameCollisions")


def check(ok):
    if not ok:
        raise ValueError("blocked: invalid or unverified dry-run input")


def templates(profile, external):
    check(type(profile) is int and profile in PROFILES and type(external) is bool)
    result = {}
    for role, ram, cpu, disks in zip(ROLES, PROFILES[profile][1:5], (2, 4, 2, 2),
                                     ([40], [32, 24, 44], [8], [16])):
        if role == "Proxy" and external:
            continue
        result[role] = dict(
            Name="Career-" + role, Generation=2, State="Off", ProcessorCount=cpu,
            MemoryStartupBytes=ram * 2**30, DynamicMemoryEnabled=False,
            AutomaticStartAction="Nothing", AutomaticCheckpointsEnabled=False,
            CheckpointType="Disabled", SecureBoot=True,
            SecureBootTemplate="MicrosoftUEFICertificateAuthority",
            dedicatedVhdxGiB=disks, disposable=(role == "Validator"),
            networkAdapters=[], integrationServices=[], enhancedSession=False,
            clipboard=False, sharedFolders=[], redirectedDevices=[], hostSockets=[],
            passthrough=[], attachedMedia=[], nestedVirtualization=False)
    return result


def stages(profile, external):
    first = ["Collector"] if external else ["Proxy", "Collector"]
    if profile == 32:
        first.append("Analyzer")
    if profile == 16:
        return [first, ["Validator"], ["Analyzer"]]
    return [first, ["Analyzer", "Validator"], ["Analyzer"]]


def plan(host, profile, external=False, inventory=None, *, rollback_review=False):
    vms = templates(profile, external)
    check(type(host) is dict and set(host) == set(REQUIRED + NUMERIC + ("mode", "externalBrokerVerified")))
    check(host["mode"] == "synthetic" and all(host[k] is True for k in REQUIRED))
    check(host["externalBrokerVerified"] is external)
    check(all(type(host[k]) is int and host[k] >= 0 for k in NUMERIC))
    check(host["logicalProcessors"] >= 4 and host["diskFreeGiB"] >= 200)
    check(host["startupOverheadMiB"] > 0 and host["reservedNameCollisions"] == 0)
    usable, free = host["usableMiB"], host["freeMiB"]
    windows, *_, peak, ceiling, margin = PROFILES[profile]
    check(usable >= profile * 1024 and free <= usable)
    occupied = usable - free + host["startupOverheadMiB"]
    check(occupied <= windows * 1024)
    previous = []
    transitions = []
    for group in stages(profile, external):
        total = sum(vms[r]["MemoryStartupBytes"] for r in group) // 2**20
        check(total <= peak * 1024 and occupied + total <= ceiling * 1024)
        check(usable - occupied - total >= margin * 1024)
        transitions.append(dict(
            sealBeforeStop="Collector" in previous,
            stop=[r for r in previous if r not in group],
            discardValidator="Validator" in previous,
            requireReleasedMemoryAndFreshPreflight=True,
            start=[r for r in group if r not in previous],
            running=group, guestMiB=total))
        previous = group
    result = dict(mode="dry-run", deploymentAuthorized=False, production=False,
                  profileGiB=profile, minimumFreeGiB=margin, vms=vms,
                  transitions=transitions, finalStop=previous)
    check(type(rollback_review) is bool)
    if rollback_review:
        check(inventory is not None)
    if inventory is not None:
        managed = inspect_inventory(vms, inventory)
        if rollback_review:
            result["rollbackReviewOnly"] = [
                dict(item, action="review-unregister-only", retainDisks=True,
                     separateApprovalRequired=True) for item in managed]
        else:
            check(len(managed) == len(vms))
            result["matchingSyntheticVMs"] = managed
    return result


def identifier(value):
    check(type(value) is str and str(UUID(value)) == value and UUID(value).int != 0)
    return value


def inspect_inventory(vms, inventory):
    """Compare separately recorded ownership and current state. Never emit deletes."""
    check(type(inventory) is dict and set(inventory) == {"deployment", "ledger", "observed"})
    owner = identifier(inventory["deployment"])
    ledger, observed = inventory["ledger"], inventory["observed"]
    check(type(ledger) is dict and type(observed) is dict and 0 < len(ledger) <= len(vms))
    check(set(ledger) <= set(vms) and len(set(ledger.values())) == len(ledger))
    check(set(observed) == set(ledger.values()))
    review = []
    for role in reversed(vms):
        if role not in ledger:
            continue
        uid = identifier(ledger[role])
        expected = dict(deployment=owner, createdHere=True, exclusive=True, vm=vms[role])
        # Exact JSON types matter, including false versus zero.
        check(json.dumps(observed[uid], sort_keys=True) == json.dumps(expected, sort_keys=True))
        review.append(dict(vmId=uid, role=role))
    return review


def unique(pairs):
    obj = dict(pairs)
    check(len(obj) == len(pairs))
    return obj


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--profile", required=True, choices=PROFILES, type=int)
    parser.add_argument("--external-broker", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--inspect-config", action="store_true")
    mode.add_argument("--rollback-review", action="store_true")
    args = parser.parse_args()
    try:
        raw = sys.stdin.buffer.read(65537)
        check(len(raw) <= 65536)
        request = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
        compare = args.inspect_config or args.rollback_review
        keys = {"host", "inventory"} if compare else {"host"}
        check(type(request) is dict and set(request) == keys)
        if compare:
            check(type(request["inventory"]) is dict)
        result = plan(request["host"], args.profile, args.external_broker, request.get("inventory"),
                      rollback_review=args.rollback_review)
    except (ValueError, TypeError, RecursionError, OSError):
        parser.error("blocked: check synthetic inputs, ownership and capacity")
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
