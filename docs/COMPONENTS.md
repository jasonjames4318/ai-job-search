# Phase 3B · Independent offline demonstrations

Baseline `1df9a20a61b6dee4e434cd6ee66bb8b030c5ad80`. Run with Python 3.10+
from the trusted project root or the root of one extracted component package.
No installation, credentials, accounts, VM APIs, AI models or site packages
are needed. Use synthetic fixtures only.

    python -B -S -m apps.collector --help
    python -B -S -m apps.collector --offline
    python -B -S -m apps.analyzer --help
    python -B -S -m apps.analyzer --demo

The collector processes one bundled job through the Phase 2 discovery engine.
It replaces the entire source registry in memory with one reserved .invalid
origin and builds a temporary index and detail fixture. Its fixed argument
list never requests live mode. Missing or rejected input stops the run.
The analyzer counts distinct projects per skill and lists declared skills
without project evidence. It does not read collector results, evaluate job fit
or use a network client. Either command runs in isolation and in either order.

## Preliminary contracts

Both programs require their own UTF-8 JSON object in config, at most 64 KiB,
with unique keys and exactly the fields below. The files are packaged test
fixtures. A synthetic flag cannot determine whether input actually contains
personal information. Do not substitute real records.

| File | Required fields |
|---|---|
| config/collector.json | schema = collector.demo.v1, storage = collector, as_of (ISO date), fixture with title, employer, posted (ISO date) and description. Each value is 1–2048 printable characters without angle brackets. The posting must pass the configured technical, integrity and date filters for IT. |
| config/analyzer.json | schema = analyzer.demo.v1, storage = analyzer, fixture with synthetic = true, skills and projects. Each of 0–100 projects holds only skills. Each list has 1–64 labels of 1–40 characters using ASCII letters, digits, spaces and + . # / -. Labels begin with a letter or digit and are counted case-insensitively. |

Each successful invocation prints one deterministic JSON object to stdout.
Both include synthetic = true. Collector output uses collector.summary.v1
with records, country and status. Analyzer output uses analyzer.summary.v1
with project_count, projects_per_skill and without_project_evidence. Missing,
malformed or unsupported demo inputs return a nonzero exit without a success
summary. Data is parsed as text, never evaluated as code or instructions.
No transfer format, signature, import command or private database exists here.

## Minimal file inventories

Both packages need apps/__init__.py and apps/runtime.py. Install separate
copies of those files and give each package its own trusted root.

- Collector adds apps/collector, config/collector.json, config/search/international.json,
  tools/discover_jobs.py, tools/discovery and tools/{posting_guard,page_decode,
  job_key,rank_state,robots_check}.py. The latter helpers include transitive
  imports. The legacy transport remains available to the original discovery
  CLI. Do not use the legacy CLI as an isolation boundary.
- Analyzer adds only apps/analyzer and config/analyzer.json. Its Python
  dependencies include argparse, pathlib, tempfile, json, stat, re and
  collections. Python may import urllib.parse for path handling.
- Both use the standard library only. Development tests and Git are unnecessary
  for running the packages. Keep configuration and modules read-only.

## Storage and security assumptions

Each slot is fixed under .job-private/components relative to the package root.
The application accepts no arbitrary storage path. Pre-create only its own
slot writable by the runtime user. Reserve the parents for the administrator.
A temporary child is removed on normal exit. The analyzer keeps calculations
in memory. An interruption may leave scratch files. Protect console output
and clean stale scratch directories under administrator control.

These checks reject traversal, alternate names, overlap and detected symlinks
or reparse points. They do not prevent path substitution races, bind mounts,
malicious Python environments, mount aliases or direct filesystem access by
another process with the same OS identity. Use trusted configuration, search
rules and interpreters. Run only from a trusted directory. No ACL, firewall,
VM, data gateway or OS enforcement is installed. A malicious administrator or
modified package can override demo controls. Keep production transfer disabled
pending Phase 3C and the [deployment gates](SECURITY-ACCEPTANCE.md).

## Reproduce validation in the repository

    python -B -m unittest tests.test_analyzer tests.test_collector tests.test_component_boundaries
    python -B -m unittest tests.test_discovery tests.test_list_portals tests.test_job_key tests.test_scrape_state tests.test_scrape_contract tests.test_scrape_provenance tests.test_security_guards
    python -B tools/security_guards.py
    git diff --check

The boundary tests copy each inventory into a clean temporary directory,
strip environment variables except Windows runtime essentials, disable user
and site paths, and abort on Python socket or subprocess audit events.
They also reject network-client imports for the analyzer and compare repeated
outputs. These are application tests. They cannot certify OS isolation.

The [Phase 2 CLI](../DISCOVERY.md) retains its defaults. Its Python main
function now optionally accepts explicit arguments, cache_root and reports
for isolated replay. Phase 3B never opens the legacy replay archive.

## Phase 3C synthetic extension

The [offline transfer harness](TRANSFER.md) adds separate optional modules.
The original commands remain independent and require no cryptography.
For the minimal Phase 3B demos include only package initializers, each
role's __main__.py and analyzer/analysis.py alongside the common runtime,
configuration and discovery dependencies listed above. Exclude transfer
and issuer modules from these demo packages. Production transfer stays disabled.
