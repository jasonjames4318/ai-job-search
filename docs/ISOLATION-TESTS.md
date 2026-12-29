# Phase 3D.1 security acceptance matrix

Specification only. No deployment gate has been executed. Use this matrix
with [the mandatory suites](SECURITY-ACCEPTANCE.md), [host checklist](HOST-COMPATIBILITY.md)
and [deployment specification](DEPLOYMENT.md). All checks use synthetic data.
A software pass cannot establish OS confinement. An OS policy file cannot
establish effective enforcement. Require independent observations on the
actual target for every deployment gate.

## Traceability to the original acceptance suites

Every original outcome and evidence requirement in
[SECURITY-ACCEPTANCE.md](SECURITY-ACCEPTANCE.md) remains mandatory.
The IDs below locate the checks. Coverage means specified, never passed.
Keep the original operational requirements for supply chain, updates,
audit retention, backup schedules and incident response in force.

| Original gate | Matrix IDs | Required focus |
|---|---|---|
| Compatibility | A1, A2 | Run applicable Phase 1–3C regressions, explain skips, preserve CLI, replay, reports and country priorities. Start Analyzer without AI or Codex |
| Transfer validation | A2 | Both validators, valid controls, malformed inputs, depth, duplicates, unknown fields and versions, exact limits and one above, no partial imports |
| Authenticity and replay | A2, A4 | Altered bytes, manifest swaps, foreign keys, stale sequences, duplicate IDs, expired and future batches. Zero added rows on replay |
| Crash recovery | A2 | Interrupt before and after each persistence boundary. Verify records and replay state together and unchanged state on failure |
| Hostile valid content | A2 | Flag designated pay, identity, instruction, formula, markup and conflict fixtures. No active content, tool calls, network or private writes. Repeat with AI off and on if shipped |
| Updates and logs | A4, B10 | Accept approved valid release only. Reject unsigned, revoked, altered, downgraded and unapproved releases. No synthetic secrets or record text logged. Stop on audit failure |
| Network separation | B2, B3, B4 | Zero adapters offline, independent probes, allowed positive control and denied destinations including private addresses |
| Host and guest isolation | B5 | Verify device inventory and zero canary reads or leaks |
| Gateway containment | B5, B7 | Deny host paths, private stores and keys. No host previews, parsing or guest mounts |
| One-way transfer | B8 | Reject all return messages. No Analyzer marker in Collector storage or host transfer output. Never reuse ejected media |
| Least privilege | B5, B6, B10 | Deny changes to interpreter, dependencies, models, templates, policy, keys, code and audit history. Deny importer private reads |
| Emergency stop | B9 | Test under controlled traffic, including an unresponsive guest |
| Recovery | B9, B10 | Disconnected encrypted restore into isolated guest, replay denial and key custody |

## A. Cloud or isolated build checks

| ID | Evidence and pass condition |
|---|---|
| A1 | Compare each package against the role inventory. Reject extra modules, secrets, writable imports, missing hashes and unapproved dependencies. Demonstrate independent startup with no other role present |
| A2 | Repeat [component tests](COMPONENTS.md) and [transfer tests](TRANSFER.md). Require valid imports, zero partial writes, one commit under concurrent replay, zero tool execution and no unexpected network attempts |
| A3 | Model policy omissions, direct routes, stale permits, missing proxy, writable media, shared paths and conflicting resource IDs. Each invalid plan must be rejected before change. Valid isolated plans must pass |
| A4 | Substitute synthetic objects between custody steps, change manifest or approval, expire keys and simulate worker and audit failure. Require zero unauthorized releases. Verify signed update, rollback and hostile-content cases in suite A |
| A5 | Compare planned changes and their inverses against a synthetic host inventory. Unrelated objects must remain identical. Drift must halt reversal. Verify RAM peaks for each scheduled profile |

A1–A5 are future verification requirements. Existing Phase 3C evidence
covers only part of A2. Cloud simulations cannot qualify real media or keys.

## B. External controls and actual host acceptance

Use distinct random synthetic canaries for mock host files, mock browser
and credential stores, private guest data and the reverse direction. Never
probe real profiles or credentials. Verify readability by the authorized
test owner first. Use controlled endpoints and packet capture outside the
guest. Run with the application stopped as well as running. Repeat after
reboot and policy or software changes.

| ID | OS or hypervisor control | Required host evidence and pass condition |
|---|---|---|
| B1 | Platform and resources | Completed checklist, boot and load measurements within budget, no unplanned devices or changes to unrelated settings |
| B2 | No Analyzer or worker NIC | Host inventory shows zero adapters. DNS, TCP, UDP, IPv4 and IPv6 probes yield zero external packets or connections |
| B3 | Collector restricted uplink | Proxy log and independent capture show one permitted synthetic HTTPS request. Zero successful direct, redirected, unapproved, DNS, LAN, host, metadata or tunnel requests |
| B4 | Fail-closed enforcement | Separately stop proxy, firewall and policy health source in a disposable test segment. Test active flows, new requests and restart. Zero bypass traffic, no continued forwarding on loss, no release until reauthorized. Never disable unrelated host protections |
| B5 | Host and guest isolation | Inventory confirms sharing and redirection off. Collector and worker read zero protected canaries. No protected markers in traffic, staging or logs. Importer reads zero private files |
| B6 | Service identities and mounts | Normal operation succeeds without elevation. Attempts to change trusted code, configuration, interpreter, keys, logs, mounts, ancestors and SQLite paths outside the allowed store all fail. Observe OS denials |
| B7 | Worker containment | Exhaust each worker limit independently. Supervisor enforces 256 MiB, 30 seconds and 32 MiB scratch. No image released. No worker key access or persistent writes. Host trace shows no guest filesystem mount or payload parsing |
| B8 | Sealing and transfer | Attempt replacement, rename, stale handle reuse and concurrent writes at every handoff. Require prevention or rejection before release. Verify image identity, one good import, zero reverse writes or markers, no writable remount or reused media |
| B9 | Emergency and recovery | Host timestamps prove egress and release stopped within ten seconds with guest unresponsive. Isolated encrypted restore matches all records and digests, denies access without recovery material and rejects old batches |
| B10 | Rollback and maintenance | Compare scoped before/after inventories. Zero unrelated changes. Reject unsigned or downgraded releases, unauthorized log changes and failed audit writes. Verify offline recovery and key rotation |

For every row retain sanitized test ID, UTC time, tester role, platform,
release and policy hashes, expected and actual outcome, evidence references
and disposition. Store evidence outside Git. Remove raw payloads, identifiers,
secrets and canary values from logs. A failed, skipped or unverified required
check blocks release. Require separate explicit owner acceptance after both
suites pass. No personal or financial workload is authorized.
