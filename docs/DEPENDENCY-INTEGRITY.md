# R2a.3 · Offline dependency integrity (F6)

Baseline `5e9ae3bf0ad0437be7db2093a944c3bfb2dfc76f`. Development evidence
only. **No approved artifact set or current advisory clearance exists.**
The [inventory](../config/runtime-dependencies.json) has status `observed`.
The [comparison tool](../tools/dependency_gate.py) accepts only that status
and rejects any approval classification. Neither file belongs in the five [role distributions](R2A1-DISTRIBUTIONS.md).
No install, runtime auto-check, download, update or production entry point is added.

## Observed reference profile

Debian 13, Linux x86-64, CPython 3.12.14, ABI cpython-312-x86_64-linux-gnu.
Only this profile is described. Exact versions are comparison values for
review, not recommendations to install. Different builds need new evidence.
The JSON lists SHA-256 per relative file. Map python/ to the interpreter
prefix and system/ to the OS root when collecting evidence. Never point
the verifier at a running OS. Use a separate immutable staging directory.

| Role | Groups in the staged dependency inventory | Files | Direct requirements beyond common Python |
|---|---|---:|---|
| Collector | common, collector | 72 | Replay, parsing, CSV and export. No HTTP client dependency |
| Private Analyzer | common, analyzer | 64 | Standard library only |
| Validator | common, validator | 64 | Contract validation, no signing dependency |
| Issuer | common, issuer, crypto | 184 | Ed25519 signing, secure random source and UTC |
| Public Importer | common, importer, crypto | 184 | Ed25519 verification, UTC and SQLite |

These counts describe dependency audit inputs, separate from application files.
Each role selects only its own groups. The crypto group includes transitive
package review material. Do not copy all staged files into a runtime image.

- The existing cloud interpreter provides built-ins including _hashlib,
  _sqlite3 and _ssl. Python reports SQLite 3.53.1 and OpenSSL 3.5.8.
  The interpreter digest covers embedded code. SQLite is used by the importer.
  The presence of SSL support does not authorize network access.
- The installed cryptography 50.0.0 metadata declares cffi >=2.0.0 for CPython.
  cffi 2.1.1 declares pycparser (observed 3.0). The typing-extensions marker
  for Python below 3.11 does not apply. No extras are authorized.
  WHEEL tags observed include cp311-abi3-manylinux_2_34_x86_64,
  cp312-cp312-manylinux_2_17_x86_64 and py3-none-any respectively.
  The cryptography backend reports OpenSSL 4.0.1. No separate libssl or
  libcrypto mapping was observed. Do not infer the provenance of linked code.
- The crypto roles loaded cryptography's _rust.abi3.so and the CPython
  _cffi_backend extension. The inventory also covers installed .py sources,
  METADATA and WHEEL for the three declared packages. cffi's Python interface
  and pycparser are transitive review inputs, outside the F3 import allowlist.
  The full wheels, build systems, test data and package managers are excluded.
- OS package labels from local dpkg are libc6 2.41-12+deb13u4 and libgcc-s1
  14.2.0-19. Common mappings include the glibc loader, libc, libpthread,
  libdl, libutil, libm and librt. Only crypto roles observed libgcc_s.
  The native_needed table records readelf DT_NEEDED edges. CPython has an
  origin-relative library search path. Protect adjacent directories as well.
- Linux kernel, vDSO, procfs, clocks, randomness, locale and filesystems are
  platform services. AppArmor, systemd, VM, proxy, media and trusted signing
  infrastructure require separate [deployment acceptance](ISOLATION-TESTS.md).
  The offline harness uses libseccomp. It is not a role dependency.

## Reproducing and interpreting the inventory

In an isolated build lab with denied networking, use the existing independent
demo and synthetic signed-handoff tests. For this snapshot a development
exit probe recorded module file origins and executable file mappings from
/proc/self/maps in the fresh child processes. Exclude application files,
normalize the two prefixes above and intersect role sets for common files.
Group additional paths shared by issuer and importer under crypto. Add the
declared package review inputs above. Inspect ELF headers with a trusted
offline reader, compare package metadata and hash regular files. To reproduce
the layout check, map each file group to its sorted path list, serialize with
Python json.dumps using sort_keys=True and default separators, and take SHA-256.

This is a workload trace, not an exhaustive OS image manifest. It can include
harness imports and source paths reported by frozen modules. It can miss
early or unloaded modules, caches, data files, optional paths and future
dynamic loads. No independent upstream version, build, license, binary
authenticity or vulnerability conclusion follows from local observations.
The inventory does not include original installer or wheel archive hashes.
Collect those independently before installation. Reconcile startup bytecode,
all native load paths, platform resources and untraced branches on each target.

## Observation only

Production authorization is unconditionally unavailable. The previous interface
let one caller supply both an approval label and the digest used to check it.
The only supported operation now compares loose files with an observed
inventory. From a separate trusted Linux interpreter, use absolute paths
to the inventory and a sealed single-filesystem staging directory.

    /trusted/python3 -I -S -B tools/dependency_gate.py observe ROLE /review/inventory.json INVENTORY_SHA256 /sealed/role

ROLE is collector, analyzer, validator, issuer or importer. The inventory covers
all roles. Stage only the requested role's files. The caller's SHA-256 checks
consistency before parsing. Exact schema, versions, graph, paths and selected
hashes must match. Limits are 256 KiB for JSON and 64 MiB per artifact.

| Exit | Integrity | Interpretation |
|---|---|---|
| 3 | match | Bytes agree with caller inputs only |
| 1 | rejected | Invalid inventory, failed check or artifact mismatch |
| 2 | No report | Invalid invocation, including the former positional interface |

A completed comparison emits JSON with `production_authorized: false`,
`authority: "unavailable"` and `independent_authenticity: "unverified"`.
No exit status authorizes installation or release. There is no zero exit
for a match. Missing or malformed output is a failure. The Python function
`observe` returns None on agreement and raises on failure. No configuration,
argument, environment variable or development mode can grant approval.

Relabeling as approved fails even with a fresh digest. Substituting native
bytes and updating all corresponding hashes can still produce an observational
match. This is expected when one party controls all comparison inputs.
Never use a match as an admission signal or connect it to a deployment action.

## Future independent approval and installation requirements

1. An independent reviewer must obtain authenticated upstream releases,
   signed repository metadata, matching archive digests, licenses, build
   attestations and current advisories outside the runtime. Check embedded
   libraries and exact OS builds. Never derive approval from the candidate's
   own hash, filename, RECORD, observed inventory or a digest shipped beside it.
2. On a separate trusted build system verify signatures and archive hashes
   before processing. Use a disposable networkless staging environment with
   no secrets. Reject unsafe paths, links, special entries, duplicates,
   unsupported tags and undeclared dependencies. No source builds, package
   hooks, resolver fallback or install scripts in the runtime. This tool
   checks loose artifacts only. It never opens an archive as executable code.
3. Independently derive exact expected installed bytes from reviewed artifacts
   or reproducible builds. Reconcile every discrepancy and missing resource.
   A separate authority must authenticate the reviewer and sign an independent
   release decision binding exact artifact and image digests, platform, roles,
   versions, expiry and anti-rollback state. Protect signing credentials and
   trust anchors outside the artifact supplier's control. An independent
   supervisor must verify signatures, scope, freshness and revocation before
   any release, failing closed on unavailable or ambiguous evidence. Neither
   the authority nor the supervisor exists here. Do not repurpose this CLI.
4. After separate approval, have an administrator assemble an offline image
   from approved artifacts and a reviewed installation recipe. Check exact
   post-install inventory, ownership, file modes, capabilities, labels and
   licenses separately. Seal the image and bind release to that image. Repeat
   F2/F3 and transfer tests in a clean clone before any deployment decision.
   No automatic installation, code replacement or online recovery is allowed.

The verifier rejects visible links and checks file identity during reads.
It cannot defeat privileged swaps, bind mounts, loader configuration changes,
preloads, same-device aliases or changes after verification. Do not verify
a mutable directory then execute from it. Enforce immutable custody, clean
environment, protected interpreter, trusted loader and cache, fixed native
search paths and effective runtime mapping checks externally. F3 startup
checks are complementary. They do not authenticate native dependencies.

## Manual maintenance and release gates

Before each release, after a security notice and at least monthly while in use,
review current authenticated advisories for Python, cryptography, both OpenSSL
builds, SQLite, cffi, pycparser, the OS and toolchain. Record evidence dates,
affected builds, backports, exposure, reviewer and decision. Unknown or stale
evidence blocks release. Isolate affected deployments, propose narrowly scoped
updates and repeat independent verification in a new staging area. Review
version, graph and layout changes explicitly. Require manual approval and a
tested rollback to a still-approved image. Never roll back replay receipts.

Run the developer tests with the existing offline filter

    python3 -B -c 'from benchmarks.offline import offline; offline(); import unittest; unittest.main(module=None)' tests.test_dependency_gate tests.test_runtime_dist

Synthetic tests exercise comparison and denial only. F6 remains open for external
provenance, advisory review, independent authorization, clean offline rebuild
and actual target verification. All [R1.4 gates](R1-4-DECISION.md) remain.
