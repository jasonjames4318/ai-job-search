# Phase 3A · Local application architecture

Design baseline: `8224ef7b004f8ec5c22d85d14b71e57fd489b352`.
These are proposed requirements. No deployment has passed the
[security acceptance tests](SECURITY-ACCEPTANCE.md).

## Decision and scope

Use two persistent guests on a trusted Windows host. Hyper-V is the first
deployment candidate. Any platform must demonstrate equivalent isolation,
read-only media, bounded file transfer and independent shutdown. Keep VM
management outside the Python application. Each component consumes explicit
files and local configuration. Neither Codex, Claude, an AI model, a GPU
nor a cloud service is required for core operation.

Keep [existing discovery](../DISCOVERY.md), CLI options, offline replay,
14-country profiles, exports, tests, agent instructions and templates intact.
Use separate installation manifests to select production files. Keep the
development checkout and legacy agent integrations outside production guests.
Discovery reports, search state and raw archives stay on the collector.
An explicit export projection will select public fields for transfer.
A personal report or a personalized search request must never cross back.

## Trust boundaries and external controls

Assume a compromised collector and malicious public records. Trust the patched
host, hypervisor, administrator, release keys and policy configuration. A
trusted signature does not establish accuracy. Use separate non-admin OS
identities with default-deny permissions. The administrator owns binaries,
interpreters, libraries, import paths, templates and policy files. Mount them
read-only at runtime. Disable user packages and imports from writable paths.

| Principal | Allowed | Enforced exclusions |
|---|---|---|
| Collector | Read generic search configuration. Write bounded public cache, state and export spool. | Host firewall or isolated switch forces all traffic through a controlled egress proxy. No private volumes, host services, personal browser, user secrets or VM-management credentials. |
| Gateway validator | Read one sealed input. Write one bounded output to disposable scratch. | Disposable offline sandbox with separate kernel, no credentials, signing key, network, host shares, device access or persistent writes. Destroy after each batch. |
| Host transfer service | Copy bounded bytes through fixed endpoints, hash and seal a new package. | Dedicated restricted service identity, isolated spool ACLs, no interactive logon, Internet, profile, browser, analyzer disk or general VM administration. Limit signing to the transfer key. |
| Administrator | Approve a release or transfer, attach or eject sealed media, manage VM policy and shutdown. | Separate account. Never preview untrusted content as administrator. |
| Analyzer importer | Read sealed media, validate independently, transact against a public-record store. | No access to private records, update keys, external tools or networking. Enforce with guest ACLs and process sandbox. |
| Private analyzer | Read local public records and authorized private files. Write encrypted local state and reports. | Remove every virtual NIC and deny guest network traffic. No host paths, clipboard, shared folders, telemetry or collector communication. |

Disable guest file copy, enhanced clipboard, drive and USB redirection,
automatic host mounts and unnecessary integration services. Restrict guest
services with OS sandbox policies such as AppArmor and systemd. The collector
may use only approved HTTPS origins and methods via the proxy. Pin allowed
paths where feasible. Restrict DNS to controlled resolution, validate every
destination at connection time, and deny direct IPv4/IPv6, LAN, host,
metadata, alternate DNS, redirects and arbitrary tunnels. Keep robots and
source policy checks. A domain allowlist alone cannot prevent disclosure to
an approved site. Never provide private input to the collector.

## One-way batch protocol, version 1

Use a disposable validation environment for each transfer. It is a temporary
gateway boundary, not a third always-on application. Where resources require
it, stop the collector before launching the validator. If the platform cannot
provide safe isolation, disable import. Never fall back to a shared directory.

1. The host pulls one bounded byte stream from the collector export endpoint
   into a new private spool object. Stop the channel and seal the snapshot.
   Reject partial or oversized input. Never mount guest-created filesystems on
   Windows. No guest filenames, archives, HTML previews, shell expansion,
   thumbnail handlers or desktop document parsers enter the host workflow.
2. A fresh restricted worker parses the snapshot against a bundled schema.
   Limit it initially to 256 MiB memory, 30 seconds wall time and 32 MiB
   scratch. Fail the whole batch on error or timeout. Return only normalized
   UTF-8 JSON bytes. Treat worker output as hostile even after success.
3. The host service verifies successful completion and the byte limit, seals
   immutable output, calculates SHA-256 and generates a fixed-field manifest.
   Include protocol and schema versions, feed ID, unique batch ID, increasing
   per-feed sequence, creation and expiry in UTC, byte length, digest and key
   ID. Set expiry at most 24 hours after sealing. Sign the exact manifest bytes
   with a protected transfer key using a maintained signing library. No general
   signing API for guests. Require operator approval of batch metadata before
   release. The signature attests to transfer provenance only.
4. Build a fresh read-only image from exactly three host-named files,
   `manifest.json`, `manifest.sig` and `records.json`. Use fixed paths and
   opaque file contents. Attach only to the offline guest. Do not mount
   collector media, parse the payload or accept a guest ISO on the host.
5. The analyzer importer rejects extra files, links and oversize inputs.
   Bound manifest and signature to 4 KiB each. Verify the signature before
   interpreting the manifest using an administrator-pinned public key.
   Reject unknown keys, feeds or versions, future or expired batches, length
   or digest mismatch and previously consumed IDs or sequences at or below
   the saved maximum. Revalidate the exact hashed bytes independently.
6. In one transaction store accepted public records, quarantine decisions,
   batch ID and sequence. A crash leaves all or none. Eject and discard the
   image. Never return media, acknowledgments, analyzer logs, errors or
   selections to the collector. Keep retry decisions local. After recovery,
   reconcile the sequence with the trusted issuance log before reopening imports.

### Payload contract

A jobs.v1 payload contains one object with exactly one records array.
Limit to 8 MiB total, 1–1,000 records, depth six, 64 KiB per record,
16 KiB per description and 2 KiB per URL. Require strict UTF-8, unique
keys, valid Unicode, finite typed values and no unknown fields. Reject
control and directional override characters except ordinary text line breaks
and tabs. Do not resolve external references or fetch schemas.

Each record requires source ID, source record ID, title, organization, country
code, location, original public HTTPS listing URL, retrieval time in UTC and
plain-text description. Optional fields are posting and closing dates,
public application URL, skill labels, experience evidence, language, work
authorization, sponsorship, nationality, relocation and compensation evidence.
Use explicit null for unknown optional values. Enforce source-specific host
rules and disallow credentials in URLs. Keep URLs inert. No raw responses,
attachments, private inputs, commands, formulas, templates or model files.
Missing required evidence prevents export without deleting discovery results.

### Valid data can still be dangerous

Keep public facts and private decisions separate. Preserve source, time and
uncertainty. Quarantine suspicious instructions, inconsistent dates, implausible
pay, impersonation and conflicting claims for offline review. Never overwrite
trusted private facts from an import. Render text with context-specific escaping,
neutralize spreadsheet formulas and prohibit active links, external resources,
macros and TeX shell escape. Isolate document parsers. Provide an optional
offline model only the minimum authorized context in a restricted process.
Give it no tools, shell, file access beyond its model, or authority to act.
Validate outputs as untrusted suggestions. The application must work without it.

Reserve a separate future market-data schema with instrument, venue, currency,
units, timestamp, provenance and bounded decimal values. Require independent
checks of stale or abnormal prices. Keep positions, accounts and calculations
offline. Do not derive collector queries from holdings or enable order execution.

## Phase 3B boundary

Plan separate Python entry points with explicit input and output contracts,
component dependency inventories and synthetic smoke tests. Reuse Phase 2
discovery unchanged. Demonstrate local analyzer startup without network
dependencies or AI. Defer transfer implementation, signing, VM provisioning,
production policy and real data until separately approved.
