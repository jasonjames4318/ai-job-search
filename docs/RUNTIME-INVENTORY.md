# R1.2 runtime inventory and security findings

Audited revision `9ae6471cd7ac7d6ead97483b3e9d0735f4f25531` on `codex-migration`.

**All manifests below are untested candidates. No production package is approved.**
Keep the Collector disconnected pending F1 and production signing and transfer
disabled pending F5. Resolving those two blockers alone does not grant deployment approval.

## Candidate application manifests

Each role includes `apps/__init__.py` and `apps/runtime.py`. The latter handles
configuration, storage checks and duplicate JSON keys. Roles marked **contract**
also include `apps/transfer/{__init__,contracts}.py` for the shared schema,
canonical encoding and bounded validation. Braces enumerate individual files.
Copy these modules into isolated environments without a shared writable installation.

| Role | Contract | Additional source and configuration |
|---|---|---|
| Collector with export | Yes | `apps/collector/{__init__,__main__,export}.py`, `config/collector.json`, `config/search/international.json`, `tools/discover_jobs.py`, `tools/discovery/{__init__,experience,filtering,report,sources,verification,web}.py`, `tools/{job_key,rank_state,posting_guard,page_decode,robots_check}.py` |
| Private Analyzer demo | No | `apps/analyzer/{__init__,__main__,analysis}.py`, `config/analyzer.json` |
| Disposable Validator | Yes | `apps/gateway/{__init__,validator}.py` |
| Isolated issuer | Yes | `apps/issuer/{__init__,seal}.py` |
| Offline public importer | Yes | `apps/analyzer/{__init__,importer,public_store,quarantine}.py` |

Keep the importer separate from private analysis even inside one offline guest.
It needs an independently provisioned public pin, read-only media and separate
writable public storage. Only the issuer may exercise signing authority. No
credentials belong in a package. The Validator checks public bytes independently
of the importer. Their common contract remains a shared failure risk.

Preserve applicable licenses and manage security infrastructure separately.
Retain restricted accounts, immutable code and configuration, systemd and
AppArmor controls, mount checks, VM isolation, independent egress controls
and protected transfer custody. The synthetic Linux launcher
`deployment/linux/demo.py` and Validator fixture `deployment/linux/validator.json`
belong to deployment validation. See [Deployment](DEPLOYMENT.md) and
[Isolation tests](ISOLATION-TESTS.md).

## Runtime dependencies

- Python 3.10+ is declared. Discovery, export, the Analyzer demo and Validator
  use standard-library JSON, text, URL, date, hashing and filesystem facilities.
  Discovery imports networking modules even during replay. Future authorized
  HTTPS access requires controlled DNS, TLS support and trusted certificate roots.
- Signing and signed import require `cryptography` with Ed25519 support.
  The [transfer specification](TRANSFER.md) documents 40+ for the workflow
  including `public_bytes_raw`. Retain SHA-256 support, secure OS randomness
  and a trusted UTC clock. The importer loads verification support on demand.
- Persistence requires Python's `sqlite3` extension and native SQLite.
  Quarantine flags, public records and replay state share a transaction.
- Previous tests used Python 3.12.14, cryptography 50.0.0 and SQLite 3.53.1.
  These versions record compatibility evidence only. Verify each target's
  interpreter, native extensions, bundled or linked cryptographic backend,
  TLS libraries, SQLite, OS libraries and package-specific dependencies.

## Exclusions from application images

| Omit | Reason |
|---|---|
| Claude and Codex instructions, hooks, skills and agent settings | Development integrations add command and credential access outside the runtime workflow. |
| Portal installers, Bun, Node, browser automation, standalone fetch and upstream update tools | Avoid alternate retrieval, installation and update paths. Retain the discovery modules listed above. |
| PDF and salary utilities, pypdf, openpyxl and unrelated HTML reporting | Optional document parsers enlarge the input surface. Discovery has its own reports. |
| Git metadata, CI, package managers, development locks, PyYAML and Commitizen | Keep build and release capabilities with maintainers. Retain audited dependency records outside the runtime. |
| Tests, benchmarks, caches, databases, reports and patches | Keep harness subprocesses, synthetic signing and accumulated data out of clean images. |

## Findings and independent review

### F1 — High · Production blocker for online discovery

`tools/discovery/web.py` skips local public-address checks when an HTTPS
proxy is detected. Environment bypass rules can change the route. Direct
resolution and connection are separate operations. Require externally enforced
default denial, controlled proxy settings and destination checks at connection
time. Independently test DNS changes, proxy bypass, private destinations and
failure of enforcement before granting any connectivity.

### F2 — Medium · Legacy helper capabilities

Filtering imports `job_key` and `posting_guard`, which in turn import
`rank_state` and `page_decode`. Web policy parsing uses `robots_check.allowed`.
Standalone helpers also contain migration, file-writing and curl subprocess
paths. Discovery uses the parser without calling that curl path. Retain imports
for compatibility, restrict executable entry points and separately assess
extracting pure helpers with behavior tests.

### F3 — Medium · Import integrity

`tools/job_key.py` and `tools/posting_guard.py` prepend a local directory to
`sys.path`. The Linux demo uses role-controlled `runpy`. Verify isolated startup,
immutable module directories and rejection of module shadowing from writable
storage, user packages and environment settings.

### F4 — Medium · Filesystem confinement

`tools/discover_jobs.py` accepts a configuration path and defaults to relative
cache and report locations. Runtime and public-store checks reject unsafe paths
but cannot prevent privileged mount substitution or every check-to-open race.
Restrict generic CLI access, enforce role-specific mounts and independently test
aliases, SQLite sidecars, temporary storage and denied cross-role access.

### F5 — High · Production blocker for signing and transfer

`apps/issuer/seal.py` accepts caller-supplied approval and worker-success flags.
These simulate authorization. Require independent operator approval tied to the
exact validated bytes, protected signing authority and immutable custody through
media creation. Test substitution, false approval and failed validation with an
independent reviewer before permitting production transfer.

### F6 — Medium · Reproducible dependencies

`pyproject.toml` declares an empty base dependency list. The development lock
does not establish the signed-transfer runtime. Inventory exact target builds,
verify provenance and hashes against authenticated references, review licenses
and vulnerabilities, and test clean offline assembly with missing dependencies
failing closed.

## Evidence limits

**Static review** traced repository imports and sensitive operations. It found
explicit live retrieval and expected reporting, search-state and database writes.
No application path was identified for AI inference, telemetry, credential
harvesting, input-driven code execution, automatic installation, self-update
or background persistence. This finding excludes unaudited native binaries.

**Previous tests** exercised independent synthetic components, offline discovery,
signed transfers, replay rejection and persistence. The Analyzer demo summarizes
synthetic projects. It provides no evidence about future private workloads.

**Still unverified** are the exact packaged manifests, native dependency closure,
binary trust, effective OS and VM isolation, network controls and signing custody.
Independently test each clean role with all other roles absent and review the
shared parser against adversarial inputs before deployment acceptance.
