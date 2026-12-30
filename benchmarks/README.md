# R1.1 • offline application benchmarks

Baseline 719d04fad6a1a95f296c9d14dfcfc3a59dbc29d2. Development-only tools.
Exclude this entire directory and its results from runtime packages.
No provisioning, guest changes, live retrieval or production transfer.

## Run

Use the repository root in an isolated trusted Linux x86-64 checkout with
Python 3.10+, procfs, an existing libseccomp.so.2 with the listed syscall
names, and the existing Phase 3C cryptography package in the interpreter's
purelib directory. No installation or privileged setup is performed.
The measured environment used Python 3.12.14, SQLite 3.53.1 and cryptography
50.0.0. Use a disposable checkout without secrets. Do not run worker.py
directly. The driver accepts no dataset paths, commands or configuration.

    python3 -B -m unittest discover -s benchmarks -p 'test_*.py'
    python3 -I -S -B benchmarks/offline.py

Capture stdout to a fresh JSON file outside Git. Progress goes to stderr.
Each run creates a private temporary directory below .job-private/tmp and
cleans it on normal exit. Abrupt termination may leave synthetic scratch.
The driver fails if its process-local seccomp deny filter cannot be loaded.
Workers inherit the filter across exec, have closed input, a minimal
environment, isolated imports, no bytecode writes and a Python audit hook
rejecting socket and process launch events. Only the driver starts fixed
local workers, synchronously, with a ten-minute timeout each. The focused
test confirms inherited denial of IPv4 and IPv6 socket creation without
sending a packet. This does not certify kernel, VM or hypervisor isolation.

## Workload

Five sequential repetitions per size, fresh processes and fresh storage.
Generation is outside timings. Deterministic Demo employer JSON-LD uses
reserved .invalid URLs, one country, seven cities, four titles, technical
skill clusters, varying description lengths, 0–3 years or missing experience,
intermittent salary text and optional closing dates. Every tenth listing
duplicates the preceding requisition at another URL. Input listings are
100, 1,000 or 10,000. Expected unique counts are 90, 900 and 9,000.
A fixed March 2026 replay clock controls discovery. Signing uses the real
UTC clock, random batch IDs and fresh in-memory Ed25519 test keys. Only
the public pin is staged separately. Use a clock after the fixture dates.

1. collect runs tools.discover_jobs.main against only the synthetic archive
   and existing discovery rules with a synthetic source and dataset-sized
   link cap. It includes parsing, guards, filtering, extraction, employer
   checks, reconciliation, sorting, JSON, CSV and Markdown. Validate replay
   mode, source counts, error list and duplicate reasons.
2. export reads jobs.json, verifies counts, skills and direct provenance,
   recreates the original synthetic descriptions by ID, projects public
   fields, then serializes and checks the existing jobs.v1 batches.
   No batch exceeds 1,000 records or 8 MiB. Oversize fails the run.
3. validate calls the existing gateway normalize function for every batch
   and requires byte equality. A single worker handles successive batches
   for throughput measurement. This excludes disposable VM cycles.
4. seal uses the synthetic issuer, writing the three prescribed media files.
5. import first times an extra Ed25519 verification per manifest. It then
   calls import_demo unchanged, including its own signature verification,
   hashed-byte validation, quarantine and SQLite transaction. Counts are
   cross-checked through a read-only database connection after measurement.
6. profile runs the existing Analyzer demo with its fixed two-project
   fixture five times independently. It has no job-sized workload.

These workers are separate processes under one test identity. Scratch files
simulate handoffs, not immutable transport or independent signing custody.
No VM, proxy or validator boundary in the deployment plans is changed.

## Reading the JSON

Each sample contains one entry per stage. Summary gives median, maximum and
sample standard deviation (sd) across five runs. startup_s spans worker
launch through stage imports. Fresh interpreter startup can use warm OS
caches. wall_s and cpu_s measure the stage call after startup, excluding
post-run inspection, cleanup and interpreter exit. CPU is process user plus
system time, not host utilization. peak_KiB is Linux VmHWM at stage end,
including interpreter, imports and benchmark overhead. Do not sum peaks.
units_s is input listings per wall second for collect, unique records per
second downstream and profiles per second for the Analyzer.

Nested timers forward the original calls without changing arguments or
results and are included in stage totals. evaluate combines security checks,
skill and experience extraction and filtering. reconcile includes employer
reconciliation and deduplication. summary measures Markdown construction
only. persist includes path validation, quarantine and SQLite commit.
signature measures the extra verification only. The additional check is
included in import totals. Subroutine peaks are not isolated.

bytes and allocated are logical and filesystem-allocated output file bytes
(st_blocks times 512), excluding directory metadata. Database growth starts
from zero. Input counters cover detail pages only. Reports include all
Collector output files. Sealed media excludes the public pin. Transient
journals, device writes and VM disks are not measured. No timing is a
guarantee or a measurement of live network, boot or private workload costs.
