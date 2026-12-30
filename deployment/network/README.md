# Phase 3D.2c.1 · disconnected network policy

Baseline `3f68f111da5ab6476ef4712b7bc073d8038f9c54`. Synthetic, static review
only. No network client, activation mode, packet filter installation,
privilege elevation, switch creation, broker or production release.
The [original architecture](../../docs/ARCHITECTURE.md),
[deployment boundaries](../../docs/DEPLOYMENT.md) and
[acceptance gates](../../docs/ISOLATION-TESTS.md) still apply.

## Reproduce offline

From a trusted checkout using ordinary privileges and Python 3.10+:

    python3 -B -m deployment.network.validate_policy --profile 32 --state startup < deployment/hyperv/synthetic.json
    python3 -B -m unittest tests.test_network_policy

Reuse the [synthetic host format](../hyperv/README.md) with the dedicated
proxy VM included. For 24 and 16 use the smaller synthetic host values
documented there. Only the dedicated proxy topology is modeled. Do not feed
real inspection reports or credentials. A successful exit confirms a static
match only. Even the validated state returns networkAuthorized, production
and releaseAuthorized false. Errors, invalid arguments and missing output
must leave the system disconnected. No output is a command or a permit.

The validator reads exactly the three named JSON specifications and two
guest templates, checks the reviewed bytes before parsing, then validates
their model and the existing Hyper-V dry run. Byte pins include whitespace.
Never refresh pins automatically. A change requires independent review.
The pins detect drift relative to trusted code, not substitution of the
validator itself. Keep interpreter, imports and policy immutable under the
signed release process. No directory glob or extra deployment file is
implicitly authorized. Treat the reviewed bundle as a unit.

| Usable GiB | Stage 1 | Stage 2 | Stage 3 | Combined ceiling / free GiB |
|---|---|---|---|---|
| 32 | Proxy, Collector, Analyzer (16) | Analyzer, Validator (12) | Analyzer (10) | 30 / 2 |
| 24 | Proxy, Collector (5) | Analyzer, Validator (10) | Analyzer (8) | 20 / 4 |
| 16 | Proxy, Collector (4) | Validator (2) | Analyzer (5) | 13 / 3 |

These are memory reservations. No stage grants connectivity. Seal export,
close channels, disconnect and stop outgoing roles, confirm memory release
and repeat preflight before new starts. Destroy the worker before leaving
validation. Stop the remaining Analyzer at completion. Preserve the existing
[Linux demos](../linux/README.md), their network denial and the
[signed offline transfer](../../docs/TRANSFER.md). No return path.

## Firewall and switching contract

Current inventory is empty on every VM. Analyzer and Validator must always
have zero NICs. The two inactive nftables inputs are guest-only quarantine
templates for disposable test guests. Each dedicated inet table drops all
IPv4 and IPv6 input, output and forwarding, including established flows,
without flushing other rules. They would also block loopback. Never apply
them to the Windows host, an existing network or a shared namespace.
They do not control non-IP frames, accelerated paths, guest root or
independent upstream traffic. No global firewall changes are authorized.

The futureOnly diagram in topology.json and futurePortRequirements in
hyperv/network-plan.json are constraints, never attachment instructions:

- On an isolated private switch only the Collector and broker may be peers.
  No Windows management interface, default switch, LAN bridge, host routes,
  direct gateway, DNS, NAT, transit forwarding or general host sockets.
  Broker requests must terminate locally, never route through the proxy.
- Enforce externally at the virtual ports before attachment. Bind identity
  to the complete approved port tuple, reject extra NICs, unknown peers,
  spoofing, mirroring, tagging, trunks, nested switching, bypass offloads
  and hot-add. Deny Layer 2 by default. Require validated static neighbor
  bindings or a narrowly constrained peer-only ARP policy. Block rogue
  DHCP, router advertisements, unsolicited discovery, broadcast flooding,
  IPv6 neighbor discovery and unapproved EtherTypes. Guards alone are
  insufficient. Keep IPv6 denied throughout this phase.
- A separate transit segment must terminate at an enforcement point outside
  both guests. No shared LAN uplink. Only future separately approved broker
  requests to fixed DNS infrastructure and approved public HTTPS origins
  could qualify. No destination is authorized now. Block host and LAN
  addresses even when publicly routable, loopback, private, link-local,
  metadata, non-global and reserved ranges, mapped addresses, tunnels and
  equivalent IPv6 paths. Ordinary IP filters cannot enforce HTTPS paths.
  The request broker and endpoint verification are deferred.

## Independent interlock and failure handling

Start with detached ports and upstream default denial already in force.
Never briefly connect to bootstrap firewall rules. A trusted controller
outside both guests must verify signed policy, exact inventory, externally
observed controls and fresh health evidence before any future request for
owner authorization. Guest claims, a healthy proxy, or a watchdog alone
are insufficient. A second independent cutoff must survive primary filter
failure. If the hypervisor or network equipment cannot guarantee this,
leave Collector and Proxy disconnected. No fallback route is permitted.

A future short-lived permit must expire closed at the external enforcement
point. No automatic startup, reauthorization or permission expansion.
Before shutdown, reload or restart, revoke permits and isolate first.
On drift, stale evidence, audit failure, missing prerequisites or service
loss, keep the independent deny path engaged, cut the affected ports,
block new traffic and terminate active sessions in both directions.
Invalidate only deployment-scoped connection tracking, offload and pending
release state. Never rely on new-flow denial or an established-flow
exception. If state ownership is uncertain keep the dedicated segment
isolated and escalate to its administrator. Never flush shared state.
Recheck from a disconnected state after recovery with fresh owner approval.

Only separately authorized Hyper-V and upstream network administrators
may change dedicated virtual ports or external rules. Guest administrators
are required for future installation of nftables (GPL, no API fee).
Routine services must have no network administration privileges. Verify
versions and licensing before packaging. Preserve unrelated VPNs, adapters,
firewall defaults and endpoint protection. Record scoped object IDs and
approved before/after state. Roll back only owned objects matching the
recorded deployment state, in reverse order, without restoring access.
Stop on conflict or drift. Follow [host rollback](../../docs/HOST-COMPATIBILITY.md).

## Evidence still required

Static tests inspect templates and simulate schedules, bad interfaces,
tampering and failure states. They do not parse with native nft, establish
effective kernel rules or observe packets. Mandatory future gates:

1. Validate native nftables syntax and effective chains on target versions
   in isolated disposable guests. Verify no preexisting conflicts.
2. Independently inventory VM ports and capture controlled synthetic traffic
   outside both guests, including during boot and with guest services off.
   Require zero traffic through prohibited paths, including Layer 2,
   IPv4, IPv6, direct DNS and unauthorized interfaces. Verify zero offline
   NICs. Later B3 positive control requires a separately approved broker.
3. Exercise B4 with controlled active and new flows under separately
   authorized test conditions. Lose each enforcement and health component
   independently. Require no bypass or continuing forwarding and no release.
   Verify host emergency isolation and release inhibition within ten seconds
   even with an unresponsive guest (B9). Repeat after reboot and reload.
4. Verify canary isolation, scoped rollback and unchanged unrelated settings
   (B5, B10). Retain sanitized independent evidence. Missing, failed or
   inconclusive checks block authorization. No production operation.
