# Phase 3D.1 deployment specification

Baseline `e6a6e76eb5924a77a8caf6a93759a2a48e2b9674`. Design only. Production
transfer stays disabled. Use synthetic fixtures exclusively. The
[trust model](ARCHITECTURE.md), [component contracts](COMPONENTS.md),
[wire policy](TRANSFER.md) and [release gates](SECURITY-ACCEPTANCE.md)
remain authoritative. See [host prerequisites](HOST-COMPATIBILITY.md)
and [evidence matrix](ISOLATION-TESTS.md).

## Installation inventories

Use two independently bootable Linux guests, a fresh offline worker with
its own kernel per batch and a trusted restricted host issuer. No guest
needs the hypervisor API. Prefer Hyper-V Generation 2 and a supported minimal
Ubuntu Server LTS. Require equivalent controls on any alternate platform.
Never install the checkout, Git metadata, agent integrations, tests, other
roles' credentials, development caches or runtime installers in guests.

Each Python role gets its own trusted interpreter, standard library,
apps/__init__.py, apps/runtime.py and relevant package initializers. Include
apps/transfer/contracts.py only for transfer roles. Paths below are relative
to the approved source tree. Separate importer and analyzer execution
environments even within the same guest.

| Role | Additional approved inventory | Dependency boundary |
|---|---|---|
| Collector | apps/collector/{__main__,export}.py, config/collector.json, config/search/international.json, tools/discover_jobs.py, tools/discovery/{__init__,experience,filtering,report,sources,verification,web}.py, tools/{posting_guard,page_decode,robots_check,job_key,rank_state}.py | Standard library, trusted HTTPS roots for future online access, transfer contract for export. No signer or analyzer |
| Disposable validator | apps/gateway/validator.py | Standard library and transfer contract only |
| Host issuer | apps/issuer/seal.py | Transfer contract, cryptography and separate protected signing provider. No discovery, worker or importer |
| Offline importer | apps/analyzer/{importer,public_store,quarantine}.py | Transfer contract, cryptography, sqlite3 and administrator-pinned public key. No private analysis code |
| Private Analyzer | apps/analyzer/{__main__,analysis}.py, config/analyzer.json | Standard library only for demo. No discovery, signing or transfer library required |

Reuse the validated versions in [TRANSFER.md](TRANSFER.md) as compatibility
evidence. Before deployment record exact supported OS, Python, SQLite,
cryptography, native libraries, systemd, AppArmor, proxy, media builder
and encryption tool versions, hashes, sources, licenses and security review
in signed per-role release inventories. Verify offline before installation.
The current issuer accepts an in-process test key. Protected signing,
durable sequence issuance, isolated transport endpoints and deployment
storage mappings still require implementation and review. Keep demos intact.
No AI, cloud subscription, paid API or GPU is required.

## Privileges and storage

Normal execution never requires administrator rights. Give each service a
distinct locked non-login identity without sudo, management groups or Linux
capabilities. Use systemd confinement and enforcing AppArmor profiles.
Deny privilege gains, mount operations, new namespaces, raw devices, ptrace,
unapproved IPC, writable imports and executable scratch. Allow only explicit
files and endpoints. Start from trusted code with user site and environment
overrides disabled. Limit CPU, memory, processes, logs and disk consumption.

| Identity | Read | Write |
|---|---|---|
| collector | Generic policy and own code | /var/lib/career-collector for bounded public state, reports and export |
| validator | One sealed input and its own image | Disposable scratch and one bounded output stream |
| host copier | Fixed export endpoint and sealed objects | New objects in restricted host spool only |
| issuer | Trusted metadata and sealed bytes for hashing | Protected issuance ledger, manifest and signature only |
| media builder | Three sealed objects | One fresh image in private staging |
| importer | Read-only media, public pin and policy | /var/lib/career-public including SQLite journal, WAL and SHM |
| analyzer | Approved public view and authorized local inputs | /var/lib/career-private on separate encrypted storage |
| audit service | Fixed event channel | Protected append-only audit store with bounded retention |

Use root-owned /opt/career-app and /etc/career-app, read-only mounts,
0755 directories and 0644 nonsecret files or tighter per-role ACLs.
Executables are administrator-owned. Reserve all mount parents for root.
Use 0700 service data directories, 0600 files and umask 077. Publish only
a read-only filtered snapshot of accepted rows to the analyzer through a
trusted local step. Until available, deny analyzer access to the raw database.
Do not expose private paths to importer processes. Map fixed demo slots
to approved storage only through a later reviewed deployment binding.
Reject missing mounts, wrong volume identity, aliases or writable media
before startup. Never create fallback directories on the underlying volume.

Use private mount propagation and administrator-prepared fixed mount points.
Pin directory handles and use descriptor-relative no-link operations where
supported. Keep SQLite and sidecars in an exclusive local directory with
no competing writers outside the importer. Hold mounts stable for the whole
transaction. Path checks alone cannot close substitution races. Deny imports
on uncertain identity, permissions or mount state. Guest ACLs assume a
trusted guest kernel. External controls must still contain a compromised guest.

## Network and host isolation

The Collector has one adapter on a private segment with no host adapter,
default switch, bridged LAN, forwarding or direct NAT. Its only network peer
is a restricted application proxy. Use an isolated appliance or dedicated
infrastructure VM. On Hyper-V use a private switch and externally enforced
port filters or verified equivalent. Disable spoofing and enforce upstream
restrictions outside the Collector and proxy guests. Only the proxy has a
filtered uplink. No proxy administration over the workload segment.

Require a request broker capable of enforcing approved HTTPS origins,
methods and paths, certificate validation, response limits and source rules.
Blind CONNECT cannot enforce these controls. Reject arbitrary tunnels,
redirects and unapproved protocols. Only the broker resolves names through
controlled DNS. Check every answer and connected address including IPv6
and mapped addresses. Block private, host, LAN, metadata, link-local,
loopback and reserved destinations, direct DNS and alternate resolvers.
Prove compatibility with the legacy client before allowing online use.
No direct fallback. Approved destinations may still learn search interests.

Start disconnected. Require independent default-deny enforcement and a
short-lived external permit renewed only while firewall, proxy, policy and
audit health are confirmed. Loss of either control must block new traffic,
terminate existing flows and inhibit restart and transfer release. Require
a second independent deny mechanism that survives firewall failure, such
as an upstream interlock. A polling alarm alone is insufficient. If the
platform cannot demonstrate fail-closed behavior, keep the uplink detached.

Analyzer and validator have zero NICs and guest network denial. Disable
shared folders, clipboard, enhanced sessions, drives, USB, GPU, guest file
copy, automatic mounting and unnecessary integration services per guest.
Inventory non-IP host channels including virtual sockets. Deny all except
reviewed, role-specific endpoints. No Analyzer return endpoint. Never
expose host credentials, browser profiles, documents or management sockets.

## Sealed transfer custody

Apply the exact limits and signing order in [ARCHITECTURE.md](ARCHITECTURE.md).
The following custody requirements supplement the synthetic harness.

1. Pull one bounded stream through a dedicated fixed endpoint. Stop the
   channel, reject truncation and seal an exclusively created spool object.
   Record object identity, length and SHA-256 from the same handle. Remove
   every writer and deny rename, replacement, deletion and writable mappings.
   Never mount guest filesystems or accept filenames from guests.
2. Present only that immutable snapshot to a fresh offline worker. Bind
   completion to the batch nonce and input digest through the trusted
   supervisor. Enforce 256 MiB worker memory, 30 seconds wall time and
   32 MiB scratch externally. Discard partial output on failure. Destroy
   the worker and seal its bounded output independently. Treat it as hostile.
3. Keep input and output digests distinct. For the current canonical jobs.v1
   identity transformation require byte equality. Reject changes pending
   explicit review of any future transformation. Use retained immutable
   handles or verified immutable object versions, never a reopened pathname
   alone. Verify length and digest at each handoff. No payload parsing on
   the host. A digest alone does not prevent replacement.
4. Allocate a unique batch and increasing sequence in a durable issuance
   ledger. Sign the exact manifest bound to sealed output with a protected
   transfer-only key. Bind manual release approval to that manifest digest,
   identity and expiry. Reject stale or substituted approvals. Keep release
   keys separate. No signing endpoint accessible to guests.
5. Build fresh read-only optical media from the three fixed objects in
   [TRANSFER.md](TRANSFER.md). Verify streamed file spans against sealed
   hashes without mounting the image. Seal and hash the final image. Protect
   the attachment path and its ancestors against replacement until ejection.
   Verify the exact image identity at attachment. Present only to Analyzer
   at /mnt/career-transfer with read-only, noexec, nodev and nosuid flags.
   Importer independently verifies signed bytes. Eject and discard after
   one use. Never return logs, errors, selections or media to Collector.

On lost custody, changed identity, timeout, audit failure or ambiguous
completion, block release, isolate artifacts and require fresh approval.
This is software-controlled directionality. Covert channels, compromised
administrators, hypervisor or signing service and misleading data remain risks.
