# R2a.1 · Offline role distributions

Development-only F2 packaging for the [R1.4 decision](R1-4-DECISION.md).
Use a trusted Linux checkout of the reviewed sources. The builder is a
development tool and stays outside every image. Only synthetic tests are
authorized. Existing deployment templates do not authorize these layouts.

## Manifest

The explicit tuples in [runtime_dist.py](../tools/runtime_dist.py) are the
machine-readable allowlists. Each includes LICENSE, apps/__init__.py and
apps/runtime.py. All except private analysis include the two contract files
under apps/transfer. Counts include the license.

| Role | Files | Additional contents |
|---|---:|---|
| collector | 20 | Collector demo and export, two configs, offline discovery and pure helpers |
| analyzer | 7 | Analyzer demo, analysis and synthetic config |
| validator | 7 | Gateway package and normalize |
| issuer | 7 | Issuer package and seal |
| importer | 9 | Analyzer package marker, importer, public store and quarantine |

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

From the respective built directory, use the existing demo entry points with
a clean environment, network denied externally and no other application present.

    python3 -I -S -B -c 'import sys,runpy; sys.path.insert(0,"."); runpy.run_module("apps.collector",run_name="__main__")' --offline
    python3 -I -S -B -c 'import sys,runpy; sys.path.insert(0,"."); runpy.run_module("apps.analyzer",run_name="__main__")' --demo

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
a checkout or restrict compromised Python. F3 import integrity and F6
dependency provenance remain open. F4 storage isolation and F10 external
confinement still require deployment work. No production gate is cleared.

Run focused tests from the checkout with the existing Linux offline filter

    python3 -B -c 'from benchmarks.offline import offline; offline(); import unittest; unittest.main(module=None)' tests.test_runtime_dist

The development harness launches fixed isolated child interpreters and
denies observed socket and process launch events inside them. It compares
synthetic reports, checks pure-helper behavior and verifies signed transfer,
tamper rejection and replay rejection. Temporary exchanges share one OS
identity. Tests do not establish immutable custody, OS or VM isolation.
