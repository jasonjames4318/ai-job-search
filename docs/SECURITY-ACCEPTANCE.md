# Phase 3A · Security requirements and release gates

Applies to the [local architecture](ARCHITECTURE.md). All checks below are
planned. No control is certified by this document. The existing
[security policy](../SECURITY.md) remains in force.

## Operational requirements

- **Supply chain and updates.** Inventory code, OS packages, parsers, Python
  dependencies and optional models. Pin versions and hashes. Review provenance,
  licenses and vulnerability advisories before each release and monthly on a
  separate maintenance system. Block known exploitable critical findings.
  Build and test in isolation. Disable runtime installers and auto-updates.
  Require manual administrator approval, a signed release manifest, pinned
  release keys distinct from transfer keys, and an anti-rollback version floor.
  Deliver updates on separate read-only media. Keep a tested approved recovery
  version. Revoke compromised keys through the administrator-controlled channel.
- **Audit.** Record UTC time, component, version, batch ID, digest, action,
  policy decision and reason code in protected append-only logs with bounded
  retention. Exclude record text, URL queries, credentials and personal values.
  Keep private audit records offline. Host logs record transfer and shutdown
  operations independently. Fail closed if a required audit write fails.
- **Recovery.** Encrypt host and analyzer storage and versioned backups.
  Back up daily while in use. Keep a disconnected encrypted copy and store
  recovery keys separately. Test restores quarterly including replay state.
  Never use VM checkpoints as the only backup.
- **Incident response.** From the host disable collector networking, halt
  transfers, detach pending media and isolate affected guests. Preserve audit
  evidence. Rebuild compromised guests from approved images, rotate affected
  keys, restore verified data and repeat failed gates before resuming.

## A · Software checks with synthetic fixtures

Run without live sources. Include positive controls so accidental rejection
of every input cannot pass. Record fixture count, version and observed results.

| Test | Required outcome |
|---|---|
| Compatibility | All applicable Phase 1 and 2 tests pass. Document every skip. Existing CLI options, offline replay, report formats and country priorities remain usable. Analyzer starts with no AI or Codex. |
| Transfer validation | Both validators accept all valid fixtures and reject every malformed, oversized, deeply nested, duplicate-key, unknown-field or unsupported-version case. Test exact limits and one above. Zero partial imports. |
| Authenticity and replay | Reject every altered byte, substituted manifest, foreign key, stale sequence, duplicate ID and expired or future batch. Replaying a valid import adds zero rows. |
| Crash recovery | Interrupt before and after each persistence boundary. Records and replay state always agree. A failed import leaves the prior state unchanged. |
| Hostile valid content | Include misleading pay, false employer claims, instruction text, formula prefixes and markup. Flag all designated conflict fixtures. Zero tool calls, active content, network requests or unauthorized private mutations. Repeat with optional AI off and on if shipped. |
| Updates and logs | Reject unsigned, revoked, altered, downgraded and unapproved releases. Accept one approved valid release. No synthetic secrets or record text in audit logs. Fail closed on audit failure. |

Mocks and socket-denial tests demonstrate software behavior only. They cannot
certify a firewall, guest isolation, key protection or a one-way channel.

## B · Deployment checks on the actual Windows host and selected hypervisor

Use disposable guests and synthetic canaries only. Verify Windows edition,
virtualization support, memory and disk headroom, read-only hot attachment,
guest restrictions, protected key storage and backup recovery. Test from
inside each boundary independently of the Python client, including with
the collector application stopped. Repeat after reboot and policy changes.

| Test | Required outcome and independent evidence |
|---|---|
| Network separation | Host inventory shows zero analyzer NICs and zero validator NICs. Controlled DNS, TCP, UDP and IPv6 probes yield zero outbound connections from either. Proxy and packet logs show one allowed collector request and zero successful denied destinations, redirects, private addresses or direct DNS attempts. |
| Host and guest isolation | Zero successful reads of synthetic host profile, browser, credential and private guest canaries from collector or validator. Zero canary matches in collector traffic, logs or staging. Verify sharing and device settings from host inventory. |
| Gateway containment | Worker cannot read host paths, private stores or signing keys. Resource exhaustion ends within configured bounds with no released image. Host process trace shows no guest filesystem mount, payload preview or content parser. |
| One-way transfer | Import one synthetic batch successfully. All reverse writes, writable mounts and analyzer-to-collector messages fail. No analyzer marker appears in collector storage or host transfer output. Ejected media is never reused. |
| Least privilege | All runtime attempts to change code, interpreter, dependencies, models, keys, templates, policy or audit history fail. Importer cannot read private records. Confirm using OS permission logs. |
| Emergency stop | During controlled traffic, host intervention stops collector egress and new transfer releases within 10 seconds, including when a guest is unresponsive. Confirm by host timestamps. |
| Recovery | Restore a disconnected encrypted backup into an isolated guest. Verify every synthetic record and digest, verify old batches cannot replay, and confirm backup contents cannot be read without recovery material. |

For each gate retain sanitized evidence, machine and policy versions, tester,
date, expected and actual outcomes. Any failed, skipped or untested mandatory
gate blocks personal or financial data. Require explicit owner acceptance after
both suites pass. No private workload is authorized during Phase 3A or 3B.

## Residual risks

A compromised administrator, hypervisor, firmware or signing service can
defeat isolation. Shared hardware and timing can carry covert signals. This
design provides a software-controlled direction of transfer, not a hardware
data diode. Public queries reveal interests. Plausible misinformation can
survive validation, and local models can misinterpret it. Parser vulnerabilities,
unlocked volumes, lost keys, clock errors, backup rollback and manual exports
remain risks. Reassess physical separation if these risks are unacceptable.
