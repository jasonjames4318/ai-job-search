# Host compatibility and rollback checklist

Phase 3D.1 planning only. Every item is unverified. Complete later under
separate owner approval using disposable environments and synthetic data.
An unknown or failed prerequisite blocks the affected deployment. Never
change settings to make a preflight check pass.

## Windows and hypervisor preflight

- [ ] Record supported Windows build, servicing status and edition with
  Hyper-V entitlement (prefer Windows 11 Pro, Enterprise or Education).
  Confirm x64 hardware virtualization, SLAT, DEP, firmware enablement,
  boot policy and compatibility with existing virtualization, VPN and
  endpoint protection. Do not disable existing protections.
- [ ] Verify supported Generation 2 Linux boot with signed images, compatible
  Secure Boot trust, guest drivers, controlled UTC and independent shutdown.
  Check TPM 2.0, BitLocker, guest encryption and offline recovery material.
  Establish a protected transfer key provider compatible with Ed25519.
  TPM presence alone does not establish signing support.
- [ ] Verify per-guest integration restrictions without global changes,
  private switch isolation, external deny rules, proxy placement and
  independent fail-closed uplink. Confirm no dependency on the default
  switch or changes to existing host routes, DNS, VPN or firewall defaults.
- [ ] Demonstrate limited byte endpoints, disposable worker isolation,
  immutable host objects, protected media attachment paths, read-only
  virtual DVD hot attach and eject, separate writable volumes and no reverse
  channel. If unavailable, block transfer. Never substitute a shared folder.
- [ ] Verify signed OS, runtime and dependency inventories, enforcing Linux
  service policies, backups and offline recovery. Compare alternate platforms
  against every [deployment control](DEPLOYMENT.md) and [gate](ISOLATION-TESTS.md).
- [ ] Measure free physical memory, available logical processors, SSD
  capacity and peak boot, validation and backup use. Reject configurations
  requiring host paging to meet the isolation budget.

## Historical sizing ceilings

Use the [R1.4 sequential plan](R1-4-DECISION.md) for new trials. The table
and combinations below document prior planner limits for compatibility.
They grant no permission to overlap stages or increase the trial budgets.

All amounts are GiB of usable physical RAM. The Windows budget includes
host workloads, hypervisor overhead, host transfer services and startup
transients. Headroom is additional physical memory that must remain free.
The combined ceiling includes Windows and every running guest. These are
planning limits, not measurements or guarantees.

| Host | Windows | Collector | Analyzer | Worker | Proxy VM | Peak guests | Combined ceiling | Free headroom |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 32 | 14 | 4 | 10 | 2 | 2 | 16 | 30 | 2 |
| 24 | 10 | 3 | 8 | 2 | 2 | 10 | 20 | 4 |
| 16 | 8 | 2 | 5 | 2 | 2 | 5 | 13 | 3 |

Earlier planners allowed the following guest sets or subsets.
Finish and seal the export before shutting down its source. At each
transition stop outgoing guests and confirm memory release before starting
incoming guests. Never count suspended guests as released.

- **32 GiB** — Collector, proxy VM and Analyzer (16), then worker and
  Analyzer (12). With a verified external broker instead of the proxy VM,
  Collector, worker and Analyzer may coexist (16) with export closed.
- **24 GiB** — Collector and proxy VM (5), then worker and Analyzer (10).
- **16 GiB** — Collector and proxy VM (4), then worker alone (2), then
  Analyzer alone (5). Destroy the worker before starting the Analyzer.

Omit the proxy VM only with a verified external broker. Keep the same caps
and schedules except for the explicit 32 GiB alternative. Never bypass
the broker to save RAM. Use fixed guest allocations and disable automatic
guest starts. Before each start, verify measured host use plus startup
overhead fits the Windows budget and that existing and proposed guest
allocations fit the peak. Require the full free margin during boot and
steady state. On pressure, block starts and safely shed deployment workloads.
Do not rely on paging, compression, ballooning or overcommitment. If usable
RAM falls short, select a smaller verified profile or stop. Lower-memory
profiles are conditional trials for small synthetic workloads. The worker
VM allocation does not increase its 256 MiB process limit.

Earlier estimates used Collector 2 vCPUs and 40 GiB disk, Analyzer 4 and 100 GiB total
across separate volumes, worker 1–2 and 8 GiB disposable, optional proxy
1–2 and 16 GiB. Budget 200–300 GiB free SSD space plus disconnected backup
capacity. Include staging, encrypted volume growth and update rollback
space. No model or GPU allocation. Possible costs include Windows edition
upgrade, backup media, extra SSD capacity or a separate network appliance.
No paid API is required.

## Authority and change control

| Activity | Minimum authority |
|---|---|
| Inventory and review | Standard user wherever available. Separately authorize privileged read-only checks |
| Hypervisor feature, firmware or restart | Owner-approved Windows or firmware administrator maintenance window only |
| Create or isolate named guests and switches | Dedicated delegated VM operator, scoped to deployment resources where supported |
| External filtering and broker | Network administrator for dedicated rules and endpoints only |
| Guest installation and policy | Guest administrator during maintenance only |
| Release, attach, eject and recovery | Separate authorized operator with scoped controls. Key provisioning requires key custodian |
| Routine application use | Standard user and non-admin service identities only |

Hyper-V management rights can be broad. If delegation cannot be constrained,
reserve privileged actions for a trusted administrator. Never grant the
application or signer unrestricted VM management. Host-wide prerequisites
such as enabling Hyper-V require separate impact review and consent.

## Safe sequence and rollback

1. Before changes, record sanitized versioned state and unique deployment
   resource IDs. Check naming collisions, dependent workloads and a tested
   disconnected encrypted backup. Record the approved per-object delta and
   inverse. Reject plans requiring changes to unrelated settings.
2. Stage verified guests disconnected. Apply least privilege, storage and
   network controls first. Validate with synthetic canaries before permitting
   controlled test traffic. No automatic startup or production activation.
3. On failure, cut the dedicated uplink and freeze transfer release within
   ten seconds from the host, even for an unresponsive guest. Detach pending
   media, isolate guests, preserve sanitized evidence and revoke affected
   credentials. Never restore connectivity as part of automatic rollback.
4. Reverse only owned changes in dependency order. Compare current state
   with the recorded deployed value before reversal. On drift, stop for
   review. Never reset global firewall policy, remove shared switches,
   disable shared features or overwrite unrelated changes. Obtain approval
   before deleting disks, guests or evidence.
5. Restore an approved signed release and verified encrypted data offline.
   Reconcile replay state against the independent issuance ledger. Never
   lower the trusted release floor or rely on checkpoints alone. Compare
   unaffected host state with the preflight record. Repeat acceptance and
   require owner approval before any restart of external access.
