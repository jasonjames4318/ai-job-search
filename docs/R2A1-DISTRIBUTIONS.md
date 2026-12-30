# R2a.1–R2a.2 · Offline role distributions

Development-only F2 packaging for the [R1.4 decision](R1-4-DECISION.md).
Use a trusted Linux checkout of the reviewed sources. The builder is a
development tool and stays outside every image. Only synthetic tests are
authorized. Existing deployment templates do not authorize these layouts.

## Manifest

The explicit tuples in [runtime_dist.py](../tools/runtime_dist.py) are the
machine-readable allowlists. Each includes a generated launch.py, LICENSE, apps/__init__.py and
apps/runtime.py. All except private analysis include the two contract files
under apps/transfer. Counts include the license.

| Role | Files | Additional contents |
|---|---:|---|
| collector | 22 | Collector demo and export, two configs, tools package marker, offline discovery and pure helpers |
| analyzer | 8 | Analyzer demo, analysis and synthetic config |
| validator | 8 | Gateway package and normalize |
| issuer | 8 | Issuer package and seal |
| importer | 10 | Analyzer package marker, importer, public store and quarantine |

Keep these directories in separate environments. The last three roles are
library interfaces for the existing [synthetic protocol](TRANSFER.md).
No signer, pin or transfer supervisor is bundled into either application.
Only issuer and importer require the existing cryptography installation.
The importer also requires sqlite3. No new runtime dependencies.

## Build and verify

Run from the checkout root. Choose a new absolute destination under an
existing private, trusted directory without concurrent writers. Repeat for
each role using a different destination. For example, with a disposable
parent directory supplied in the STAGING environment variable, run

    python3 -I -S -B tools/runtime_dist.py build collector "$STAGING/collector"
    python3 -I -S -B tools/runtime_dist.py verify collector "$STAGING/collector"

Build refuses a preexisting destination. Never run a failed or partial build.
Verify compares the pristine tree with regenerated expected bytes, rejecting
unknown directories, extra or missing files, changed bytes, links and special
files. Discard failed staging trees manually after checking ownership.
Verification precedes execution. Demo runs create role-local scratch directories
that correctly fail subsequent pristine verification. Test only disposable copies.

## R2a.2 · F3 startup contract

Use only the generated launcher for each role. The old working-directory
bootstrap, direct module execution and ad hoc Python commands bypass these
checks. Existing synthetic Linux policies do not cover the new launcher.
Do not broaden them or authorize production. Approval and real confinement
tests remain necessary under F10.

1. Build and verify pristine files first. Independently protect the selected
   interpreter, standard library, native loader, role launcher (including its
   embedded file inventory), dependencies and all ancestor directories before
   execution. Use an administrator-controlled read-only tree outside temporary
   storage. The development builder does not install or set those permissions.
2. For Collector and Analyzer provision only the role's existing
   `.job-private/components/collector` or `.job-private/components/analyzer`
   directory under its root as writable scratch. The importer uses its own
   separate analyzer slot. The two parent directories must be read-only.
   The final slot must be a real directory owned by the runtime user, mode
   0700. Storage is excluded from imports. No storage is needed for --check.
3. Require a trusted supervisor to fix the absolute interpreter and script
   paths, arguments, working directory and clean environment before startup.
   Deny network and unrelated file access externally. Use a dedicated
   unprivileged user. Example paths after separate test provisioning follow.

       /opt/python/bin/python3 -I -S -B /opt/roles/collector/launch.py --offline
       /opt/python/bin/python3 -I -S -B /opt/roles/analyzer/launch.py --demo
       /opt/python/bin/python3 -I -S -B /opt/roles/validator/launch.py --check
       /opt/python/bin/python3 -I -S -B /opt/roles/issuer/launch.py --check
       /opt/python/bin/python3 -I -S -B /opt/roles/importer/launch.py --check

The three library checks only load required modules. The synthetic handoff
test calls the same activation function in fresh trusted test processes
before invoking the existing libraries. No signing or import CLI is exposed.

### Enforcement and limitations

The launcher requires isolated CPython with site processing and bytecode
writes disabled. Isolation ignores Python environment configuration and
excludes user-site and working-directory imports. Disabling site prevents
.pth execution and sitecustomize/usercustomize startup. Missing mandatory
flags are fatal, but a check inside Python cannot undo earlier startup code.

The tested layout is Linux CPython 3.12 with a single prefix, absent standard
library ZIP and fixed standard library and lib-dynload paths. Other layouts
may fail closed. No general site-packages search path is added. Only issuer
and importer can resolve cryptography and its native _cffi_backend from
the expected site directory. Unexpected import roots, hooks, writable code,
links and digest mismatches block startup. The role finder uses checked
source bytes and fixed package origins, ignoring package path additions.
It does not read application bytecode caches.

These are application startup safeguards. They cannot authenticate the
launcher itself, the interpreter or native dependencies, prevent privileged
replacement or mount races, or contain code already executing in Python.
Tests simulate non-writable trees with mode bits beneath sticky /tmp.
Same-owner chmod remains possible there. Actual deployment requires separate
ownership, immutable mounts, external launch policy and independent validation.
The launcher cannot protect against pre-interpreter environment injection
such as native loader overrides. F6 provenance remains open.

## F2 boundary and evidence

The builder extracts only the reviewed text guard, identity functions and
robots rules from legacy sources. Filtering imports the new pure modules.
The robots parser is available for policy checks and is never a fetcher.
The packaged discovery module retains replay processing without a live CLI,
web client, retrieval branches or live state update. No curl path, migration
utility, guard file CLI, developer hooks, installer, Git or AI integration
is shipped. Source tools and their tests remain intact. Do not copy entire
source directories over these packages.

Changed extraction inputs fail closed on SHA-256 mismatch. Review the
sections and rerun equivalence checks before accepting source changes.
These checks assume trusted source and builder. They cannot authenticate
a checkout or restrict compromised Python. F3 evidence applies only to the tested
launcher path. F6 dependency provenance remains open. F4 storage isolation and F10 external
confinement still require deployment work. No production gate is cleared.

Run focused tests from the checkout with the existing Linux offline filter

    python3 -B -c 'from benchmarks.offline import offline; offline(); import unittest; unittest.main(module=None)' tests.test_runtime_dist

The development harness launches fixed isolated child interpreters and
denies observed socket and process launch events inside them. It compares
synthetic reports, checks pure-helper behavior and verifies signed transfer,
tamper rejection and replay rejection. Temporary exchanges share one OS
identity. Tests do not establish immutable custody, OS or VM isolation.
