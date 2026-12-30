# ADR R1.4 · Sequential local execution and release gates

Decision for development against `536fffe90925f40795728aee39cdf308f3d7fdb1`.
Production remains disabled. Use synthetic data until all applicable gates pass
and the owner explicitly approves release. No later stage is authorized here.

## Decision and rationale

Keep two independently runnable Python applications. Collector acquires public
facts. Analyzer processes private data offline. Retain two persistent guest
images and run stages sequentially to limit concurrent memory and exposure.
Hyper-V is preferred subject to compatibility. Equivalent platforms must pass
the same tests. Keep orchestration outside the applications. No shared writable
folders, host profiles, clipboard, private search feedback or return channel.

Retain the restricted Proxy, disposable Validator and separate trusted signing
authority. Lower application memory does not justify merging trust domains.
Require independent evidence of equivalent protection and owner approval before
any substitution. Keep private analysis and public import under separate
identities even on the same offline guest.

Runtime is deterministic and independent of Codex and AI services. Exclude
agents, model inference, autonomous command execution, self-modification,
automatic updates, telemetry, mandatory paid APIs, banking or brokerage
credentials, transactions and trading. Future scheduling may launch only fixed,
owner-approved tasks. Historical optional model provisions are outside scope.

This decision supersedes earlier scheduling, sizing defaults and milestone order.
Retain [architecture](ARCHITECTURE.md), [deployment custody](DEPLOYMENT.md),
[transfer limits](TRANSFER.md), [security requirements](SECURITY-ACCEPTANCE.md)
and [isolation tests](ISOLATION-TESTS.md). Earlier planners and synthetic policies
remain inactive. A planner pass alone cannot authorize this schedule.

## R1.1 measurements

Five runs per size in Linux cloud processes. See [method](../benchmarks/README.md).
Times sum sequential stage calls per run before taking medians. Startup, fixture
generation and cleanup are excluded. Peak is the largest individual process
high-water mark including interpreter overhead. Storage is logical file size.

| Inputs | Unique / batches | Median wall / CPU seconds | Max wall seconds | Max RSS MiB | Median database MiB |
|---:|---:|---:|---:|---:|---:|
| 100 | 90 / 1 | 0.402 / 0.395 | 0.433 | 17.9 | 0.18 |
| 1,000 | 900 / 1 | 4.07 / 4.05 | 4.89 | 26.0 | 1.62 |
| 10,000 | 9,000 / 9 | 56.00 / 55.81 | 62.71 | 116.3 | 16.25 |

| Stage at 10,000 inputs | Median CPU seconds | Max RSS MiB | Median output MiB |
|---|---:|---:|---:|
| Collection and reports | 41.90 | 116.3 | 18.78 |
| Export | 4.39 | 44.9 | 11.70 |
| Validation | 4.99 | 19.9 | 11.70 |
| Synthetic sealing | 0.116 | 21.0 | 11.71 |
| Import including extra verification | 5.62 | 26.6 | 16.25 |

Detail pages used about 11.4 MiB logical and 39.1 MiB allocated. Output
sizes aggregate nine batches. The fixed Analyzer demo separately used 10.6 MiB
peak and 0.318 ms median CPU for two projects. No private workload, ranking,
proxy, guest boot, isolated signing provider or financial processing was measured.
Validation reused one process across batches. Real disposable cycles add cost.

## Proposed trial budgets, all unverified

Minimum trial host 4 physical x64 cores, 16 GiB usable RAM and 200 GiB free SSD.
Recommend 8 cores, 32 GiB and 300 GiB free plus separate encrypted offline backup.
No GPU required. Require virtualization, SLAT, DEP, supported secure boot,
encryption and all [host checks](HOST-COMPATIBILITY.md). These are engineering
estimates. Measure guest OS, page cache, security tooling and boot overhead
inside each allocation. Windows reserves include hypervisor transients, spool,
issuer and media builder. No measured OS overhead or guaranteed fit is implied.

| Role | vCPU or host CPU budget | RAM GiB including guest OS | Disk budget GiB |
|---|---:|---:|---:|
| Collector including export | 2 | 2 | 40 |
| Proxy VM | 1 | 2 | 16 |
| Disposable Validator | 1 | 2 | 8 |
| Restricted issuer and staging | 1 host core equivalent | 0.5 within Windows reserve | 1 for staging |
| Analyzer guest including separate importer | 2 | 4 | 100 across separate volumes |

Reserve remaining SSD for growth, encrypted staging, updates and rollback.
Size backups independently. The issuer estimate excludes separate hardware
provider costs. Do not add a guest or increase budgets without revalidation.

| Usable GiB | Windows cap | Peak guests | Combined cap | Minimum free |
|---:|---:|---:|---:|---:|
| 16 | 8 | 4 | 12 | 4 |
| 24 | 10 | 4 | 14 | 10 |
| 32 | 14 | 4 | 18 | 14 |

Peak simultaneous guest allocation is 3 vCPUs and 4 GiB during acquisition,
or 2 vCPUs and 4 GiB for offline processing. CPU assignments do not guarantee
physical throughput. Keep fixed RAM, no automatic starts or overcommitment.
Count suspended guests until released. Block starts if actual use plus boot
transients would breach caps or free margins. Existing planner profiles require
reconciliation and actual measurement before using smaller allocations.

## Future operating sequence

1. Check resource margins and independent default-deny controls with links
   down. For authorized online runs start Proxy first, verify external enforcement,
   then start Collector and permit only approved traffic. Otherwise replay offline.
2. Revoke egress externally, terminate sessions and stop Proxy. Finish one
   bounded export over the dedicated local channel. Close it and seal the host
   snapshot before stopping Collector. Confirm shutdown and memory release.
3. Start a fresh adapterless Validator for one snapshot. Bind completion to
   input identity, seal output, destroy the worker and confirm release. Require
   byte equality for jobs.v1. Reject partial output or any custody failure.
4. The restricted host issuer checks immutable handles, allocates a durable
   sequence and signs the exact manifest. Require independent operator release
   approval bound to the manifest digest, identity and expiry. Build and verify
   fresh read-only media. End signing access before offline attachment.
5. Boot adapterless Analyzer guest. Import under the public-only identity,
   verify pin, signed bytes, expiry and replay state, commit atomically, eject
   and discard media. Stop importer before private analysis. Shut down and
   verify release before another cycle. No acknowledgments cross back.

On drift, failure or emergency cut dedicated connectivity and freeze release
within ten seconds even if a guest hangs. Hold uncertain batches, reconcile
receipts independently and follow scoped rollback. Never change unrelated settings.

Start synthetic trials at 100 inputs, at most 1,000 per acquisition pending F9.
The 10,000-input benchmark is stress evidence only. Keep 1,000 records and
8 MiB per transfer, 4 KiB each for manifest and signature, expiry within 24 h
and all stricter contract checks. Cap each validation process at 256 MiB,
30 seconds and 32 MiB scratch externally. Keep existing synthetic service
limits unchanged. Measure worst-case extraction and group scans before tuning.
Reconciliation rose from 0.105 to 9.60 seconds between 1,000 and 10,000
single-employer inputs. Require equivalent results before accepting optimization.

## Remediation and acceptance matrix

Evidence and reachability remain in [R1.2](RUNTIME-INVENTORY.md) and
[R1.3](RUNTIME-CAPABILITIES.md). All items remain open. Blockers apply as
soon as a capability is proposed. Stage order never defers a prerequisite.

| ID / severity | Component and gate | Milestone and remediation | Verification and pass condition |
|---|---|---|---|
| F1 High | Collector and Proxy, production blocker | R4a enforce external deny, proxy-only HTTPS and controlled DNS | Actual dual-stack captures during startup, outage, rebinding and drift show zero bypass or LAN traffic, including existing flows. Cut within 10 s |
| F2 Medium | Collector package gate | R2a isolate required pure helpers and remove unnecessary CLI capabilities | Trace synthetic discovery and compare outputs. Zero curl, child commands or migration writes |
| F3 Medium | All loaders, package gate | R2a isolate startup and protect import roots | Seed writable shadow modules and hostile environment. Only approved immutable modules load |
| F4 Medium | Storage, before persistent use | R2b constrain paths, R4c enforce dedicated mounts | Exercise links, aliases, sidecars and substitution. Zero outside writes, denied private reads, ambiguous paths fail closed |
| F5 High | Issuer and media, production blocker | R4b isolate signing provider, bind independent approval to immutable custody | Replace bytes and replay approvals at every handoff. No unauthorized signature or release, zero guest key access |
| F6 Medium | Builds and maintenance, package gate | R2a pin native and Python artifacts against authenticated inventory | Rebuild offline and substitute missing or altered packages. Exact approved inventory or abort before use |
| F7 High | Importer, production blocker | R4b protect independent sequence evidence and reconcile restores | Roll back database, alter receipts and race duplicates. Halt on divergence, one valid commit, no replay after recovery |
| F8 Medium | Reports, conditional before automated rendering | R2b escape metadata, R6a isolate viewers | Render hostile Markdown, formulas and links under observation. Zero active content, navigation or external loads |
| F9 Medium | Collector, conditional before unattended collection | R2b bound aggregate work, R7a enforce run budgets | Stress concentrated groups and oversize inputs. Reject excess within declared CPU, wall, byte and memory budgets with no partial release |
| F10 High | All roles, production blocker | R4c enforce separate production identities and policies | Actual role tests allow required operations only. Zero cross-role access, privilege gains, unintended execution or policy writes |

Assume malicious application code, dependencies, installers and maintenance
utilities. A compromised process retains its OS permissions. Deny inherited
secrets, unauthorized descriptors, shell execution and writable code. Keep
installers and maintenance tools outside runtime images. Stage signed updates
offline under separate scoped authority with manual approval, independent
review, change inventory and tested rollback. Reject unexpected writes, network
use or persistence. Signatures alone cannot establish benign behavior.

## Consolidated roadmap

Each row lists proposed small milestones in order. All use synthetic fixtures.
Pull the applicable controls forward or keep the feature disabled. R4 integrates
enforcement and does not excuse missing earlier safeguards.

| Stage | Reuse and dependencies | Remaining work and acceptance |
|---|---|---|
| R2 Standalone applications | Existing CLIs, contracts, replay, reports and candidate manifests | R2a verify minimal isolated packages (F2, F3, F6). R2b expose fixed offline workflows and storage, output and workload guards (F4, F8, F9). Run each without other application files, no fallback or unauthorized writes |
| R3 Ranking and labor markets | R2 normalized public records, experience and country rules | R3a deterministic explainable scoring. R3b aggregate provenance and uncertainty. Repeated fixtures yield identical results, quality independent of geography, unknown eligibility stays unknown, no private feedback |
| R4 Mandatory security and deployment | R2 role packages, signed transfer, inactive Linux, Hyper-V and network plans | R4a network isolation. R4b custody and replay. R4c confinement and recovery. Require F1, F5, F7, F10 tests on actual infrastructure before production. No guest self-attestation |
| R5 CV and application assistance | R3 evidence and R4 offline boundaries | R5a isolate document parsing. R5b draft for manual review. Reject active documents, preserve source facts, no invented credentials, submission or network |
| R6 Local dashboard and reporting | R3 summaries, optional R5 drafts and F8-safe output | R6a inert local views. R6b explicit export. Require F8 tests, no listeners or remote assets and no automatic private export |
| R7 Independent local scheduling | R2 fixed commands, R4 enforcement and F9 limits | R7a bounded owner-approved schedules. R7b cancellation and recovery. Prove disabled default, no overlap, arbitrary commands, approval bypass or restart after emergency stop |
| R8 Public financial and stock analysis | R4 custody and existing versioned contract pattern | R8a separate public feed with bounded decimals, currency, venue and timestamps. R8b offline deterministic calculations. Reject stale or anomalous fixtures, preserve jobs.v1, no account access, private queries or orders |
| R9 Independent acceptance | Completed applicable stages, historical evidence and isolation suites | R9a independent source, binary and supply-chain review. R9b host canaries, resource trials, backup restore, shutdown and rollback. Require signed-off evidence for all applicable gates, no unresolved blockers and explicit owner approval |

Static checks and prior synthetic tests establish no deployed enforcement.
Production signing, independently protected replay state and complete confinement
remain unverified. Require independent reviewers to repeat applicable software
and host suites with synthetic canaries, including compromised-role denial,
no reverse channel, no unrelated host changes and sustained memory margins.
Record versions, evidence, exceptions and retest after changes. Unknown results
block release. Obtain separate approval for implementation, hardware selection,
privileged deployment, each enabled feature and eventual production use.
