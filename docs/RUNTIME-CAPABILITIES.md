# R1.3 runtime capabilities and privilege audit

Reviewed revision `a2bf10ff144e0c2190592f433dd83350383b3242`. This audit
extends the [R1.2 inventory](RUNTIME-INVENTORY.md). No remediation or deployment
is authorized by this document.

**Production remains blocked** by F1 (online access), F5 (signing and transfer),
F7 (trusted persistent imports) and F10 (complete role confinement). F8 gates
automated report rendering and F9 gates unattended collection.

No confirmed malicious behavior was identified in the reviewed paths.
Static analysis cannot establish the absence of malicious behavior.
A compromised Python process can exercise its operating-system permissions,
including access through inherited handles, environment variables and writable
directories. Python checks alone cannot contain that process.

## Intended capabilities and compromise impact

These are proposed limits. No deployed restriction was independently verified.
Every role requires a separate unprivileged identity, read-only code, dependencies
and policy, and a minimal environment. None needs administrator rights, code
modification, a shell, child executables, installers, self-updates or scheduling.
Limit deletion to owned scratch and explicitly authorized data lifecycle operations.

| Role | Filesystem and persistence | Network and credentials | Impact if compromised | Required independent enforcement |
|---|---|---|---|---|
| Collector | Read public inputs and rules, write scratch, public reports and search state | Offline today. Future approved proxy only. No private credentials | Falsified records or disclosure through permitted destinations | Isolated guest, restricted mounts, external default-deny firewall and controlled DNS and proxy |
| Disposable Validator | Read one public batch, return normalized bytes, disposable scratch only | No adapter or secrets | False validation or substituted output | Disposable guest, immutable input, resource caps and independent downstream checks |
| Issuer | Read approved opaque bytes, return signed package. Protect issuance history separately | No network. Exclusive access to constrained signing authority | Unauthorized signatures | Separate trusted identity, protected key provider and operator approval bound to exact bytes |
| Offline importer | Read fixed media entries, write public SQLite database, receipts and quarantine flags only | No network. Read independently pinned public key only | Corrupt records or suppress replay evidence | Read-only media, dedicated writable mount, independent audit and restore controls |
| Private Analyzer | Synthetic fixture and scratch today. Future approved records and designated private storage only | No adapter or signing credentials | Exposure or corruption of authorized private data | Offline guest, separate identity from importer, no shared host paths or automatic export |

## Execution paths verified in source

Line references use the audited revision. Library calls describe reachable operations,
not an installed production pipeline.

| Source | Behavior |
|---|---|
| `apps/collector/__main__.py:51-52`, `apps/runtime.py:47-65` | Offline demo with role configuration and temporary workspace cleanup |
| `tools/discover_jobs.py:26-59`, `tools/discover_jobs.py:76-154` | Replay or explicit live discovery, JSON, CSV and Markdown output, live search-state updates |
| `apps/collector/export.py:5-17`, `apps/gateway/validator.py:5` | Project public fields, encode bounded batches and independently normalize input |
| `apps/issuer/seal.py:10-20` | Accept caller approval flags and private key, hash payload and sign manifest |
| `apps/analyzer/importer.py:24-56` | Check media separation, verify signed manifest, expiry, digest and original payload before persistence |
| `apps/analyzer/quarantine.py:6-23`, `apps/analyzer/public_store.py:56-87` | Classify suspicious text and commit records and receipts together using parameterized inserts |
| `apps/analyzer/__main__.py:9-10` | Summarize synthetic project evidence |
| `deployment/linux/demo.py:99-134` | Check synthetic role and mount evidence, then validate fixture or load the selected application via runpy |

Proxy selection can depend on the environment (F1). Discovery calls the robots
parser. The separate fetch helper passes a derived environment to curl
(`tools/robots_check.py:116-169`). Standalone helper paths also replace or
remove files (`tools/job_key.py:313-330`, `tools/rank_state.py:129-131`,
`tools/posting_guard.py:1101-1110`). Keep these capabilities outside normal
execution (F2). Local import paths require immutable directories (F3).

Reviewed paths parse JSON and process collected strings as data. No path was
identified that executes embedded instructions, opens imported URLs automatically,
requires personal home files, runs model inference, installs dependencies or
creates background tasks. Signatures establish provenance under the pinned key.
Quarantine is heuristic and cannot establish truth or safe rendering.

## New findings

### F7 — High · Blocks trusted persistent imports

`apps/analyzer/importer.py:52-56` delegates to `apps/analyzer/public_store.py:56-87`.
A compromised process with database write access could alter both jobs and
receipts, undo quarantine or enable replay despite normal transaction atomicity.
This assumes compromise or equivalent storage access. No input-driven compromise
was shown. Keep audit evidence and sequence checkpoints outside importer control,
reconcile restores before reopening imports and test rollback detection.
See [transfer recovery requirements](TRANSFER.md).

### F8 — Medium · Blocks automated rendering of untrusted reports

`tools/discovery/filtering.py:44-52` checks metadata and
`tools/discovery/filtering.py:71-79` retains source values.
`tools/discovery/report.py:21-26` and `tools/discovery/report.py:38`
interpolate titles, locations or companies without consistently applying
the escaping used for excerpts. Accepted metadata could mislead readers or
trigger renderer-dependent resource requests when opened. Escape each output
context and test with raw HTML, remote loads and automatic navigation disabled.

### F9 — Medium · Blocks unattended collection

`tools/discovery/web.py:40-44` caps each response. Parsing and accumulation
in `tools/discovery/sources.py:27-45` and `tools/discover_jobs.py:96-130`
can still feed many records into repeated group scans in
`tools/discovery/verification.py:55-75`. Concentrated inputs could exhaust
CPU or memory and leave incomplete reports. R1.1 median reconciliation time
rose from 0.105 seconds at 1,000 inputs to 9.60 seconds at 10,000 for one
synthetic employer. This observation does not demonstrate an attack.
Set aggregate byte, record, time and memory budgets and test worst-case groups.

### F10 — High · Blocks production deployment

`deployment/linux/systemd/career-collector.service.in:14-46`,
`deployment/linux/apparmor/career-collector.in:35-56` and
`deployment/linux/demo.py:119-128` cover synthetic execution. The Collector
profile omits export and contract modules. The Analyzer demo excludes import.
Production issuer and importer policies remain outstanding. Reusing these
templates for real transfers risks failed operations or overly broad exceptions.
Define separate least-privilege policies and test both allowed and denied
operations for each role without relaxing the demo boundaries.

## Remediation order and acceptance

Existing findings and evidence are in [F1 through F6](RUNTIME-INVENTORY.md).

1. Resolve F1 and F5 first. Independently test proxy bypass, DNS changes and
   fail-closed shutdown. Verify signing custody, refusal of false approvals and
   detection of substitution through media creation.
2. Resolve F7 and F10. Test database restoration, replay and tampered receipts.
   Validate AppArmor syntax, systemd manager behavior and effective restrictions
   in real guests. Use synthetic canaries for home, host, credential and cross-role
   access. Check network adapters, inherited descriptors, process execution,
   mount substitution and code writes under compromised-process assumptions.
3. Address F3 import integrity, F4 filesystem confinement and F6 dependency
   provenance. Independently verify clean role images and native builds.
4. Reduce F2 legacy capabilities. Close F8 and F9 before their gated uses.

Previous synthetic tests covered independent components, normal replay rejection,
transaction rollback and offline processing. Existing synthetic security policies
remain inactive and provide no production enforcement. Production signing,
replay-state protection and complete role-specific confinement remain unverified.
Require independent review and actual [deployment acceptance](ISOLATION-TESTS.md)
before any production decision.
