# Phase 3D.2b · inactive Linux guest hardening templates

Baseline `91aefcf38028d977b9ceb0e465b6f21e5820bd0e`. Synthetic, offline
checks only. No installer, activation target, live workflow or import
service. Keep .in files outside system discovery paths. AppArmor may
process any filename in its configuration directory. Never copy this tree
there. There are no install sections. Manual service starts are refused.
A future authorized test harness must explicitly manage dependencies.
Do not start a unit or load a profile as part of static validation.

## Per-guest inventory and permissions

Use the [approved inventories](../../docs/DEPLOYMENT.md) with one role per
isolated image. Target a supported Ubuntu x86-64 image using systemd,
cgroup v2, enforcing AppArmor and distro Python 3.12. Confirm actual versions,
signed images and paths before use. Each role has a matching sysusers,
systemd and AppArmor template. Do not install the checkout in a guest.

| Guest | Proposed local UID and private GID | Permitted synthetic work |
|---|---|---|
| Collector | career-collector 860 | Phase 3B offline fixture replay, no live flag |
| Analyzer | career-analyzer 861 | Phase 3B synthetic summary, no private input |
| Disposable Validator | career-validator 862 | Phase 3C canonical validation of bundled validator.json only |

The sysusers entries describe new locked system identities with nologin
shell and no home provisioning. Reject any preexisting name, UID or GID,
including directory-service mappings. Verify unique matching private groups,
locked passwords, no login keys, no supplementary groups, capabilities,
sudo, polkit grants or service-management rights. Never adopt an existing
account. A collision requires a reviewed change to all ID references.

permissions.json is a desired-state inventory. Never recursively change
existing system paths or apply these modes to unrelated resources.
Require trusted root-owned parents, no writable ACLs, aliases or links,
and a verified signed inventory before launch. Give each guest only
/opt/career-app/ROLE with demo.py and the explicit application file rules
in its profile. Copy validator.json to config/validator.json only for the
worker. Keep code, Python, dependencies, units, security configuration and
policies administrator-owned and read-only to services. Pre-create the empty
.job-private/components/ROLE directory under the package as root mode 0755.
Only a private 0700 size-limited tmpfs may cover it during a run. Require
/dev/shm and ordinary temporary paths inaccessible. Confidential output,
errors and core dumps are disabled. Keep independent administrator audit
evidence of start, exit and denials without recording fixture text.

All persistent paths in the inventory are reserved and inaccessible here.
Keep public and private data on separate encrypted volumes. The existing
[transfer contract](../../docs/TRANSFER.md) keeps quarantine decisions in
the same importer-only transaction as records and replay state. Never split
that transaction or grant raw database access to the Analyzer. A future
trusted filtered read-only view is required. The importer identity is
reserved separately, never assigned to these three roles. Incoming media
must be immutable, on its own fixed read-only mount with noexec,nodev,nosuid
and no return path. These demos have no access even to that mount. No
signer, keys, private stores or shared directories belong in these images.
The Validator smoke check discards output. It does not release a batch.

## Fail closed

The templates require AppArmor, restrict syscalls, drop capabilities,
isolate devices, IPC and networking, and deny new executable launches
inside the profile. Require a zero-NIC guest for every current demo.
Independent host controls remain mandatory. A guest policy cannot contain
a compromised kernel. Do not change host networking for this milestone.

Before importing role code, demo.py checks isolated Python flags, actual
UID/GID and groups, enforcing profile label, capability sets, no-new-privileges,
seccomp filter presence, read-only package mount, scratch identity, flags,
size and empty state. Missing evidence aborts. The launcher cannot attest
its own integrity or prove the filter contents. The trusted administrator
must reject unsupported directives, failed prerequisites or unverified
effective controls before allowing execution. Never use a permissive
fallback, unconfined interpreter, writable import path or persistent scratch.

## Validation and release gates

Run the offline suite from the checkout with
`python3 -B -m unittest tests.test_linux_hardening`. It checks static rules,
mocked process and mount evidence and isolated synthetic payload inventories
with Python audit hooks. It never loads policies or starts services. The
inventory smoke test runs the payload separately from the guarded launcher.

Require separate approval for every privileged action. A guest administrator
is needed for signed package placement, account allocation, mount setup,
unit registration, profile loading, resource controls and rollback.
Every application process must run without administrative rights.

Before deployment on disposable synthetic Linux guests, satisfy all
[isolation gates](../../docs/ISOLATION-TESTS.md) and retain sanitized evidence.

1. Parse profiles with the target AppArmor parser. Verify exact interpreter,
   loader, Python library and proc paths, signal mediation, enforcing label
   on first exec, and zero shell or interpreter re-execution. Verify system
   manager unit syntax, effective merged settings, no unexpected drop-ins,
   no activation on boot and no manual start. Reject ignored directives.
2. Run each positive fixture under its actual confinement. Independently
   remove each prerequisite in disposable test copies. Require blocked
   execution for absent profiles, complain mode, bad groups, writable code,
   missing mounts, wrong identities, writable media and unexpected aliases.
3. Probe synthetic canaries as each service account. Require zero unauthorized
   reads, writes, execs, network connections, namespace changes, raw devices,
   privilege gains and access to other roles. Verify only scratch changes
   and its removal after exit. Test mount replacement and SQLite sidecars
   independently before any future import integration.
4. Verify cgroup accounting, 256 MiB memory, zero swap, 32 MiB scratch,
   30-second worker wall time and process limits using independent supervision.
   Confirm no release on exhaustion. Destroy the worker after one batch.
   Repeat after reboot, policy changes or package upgrades.

## Scoped rollback

Record signed before-state, ownership, hashes, numeric identities and
mount IDs for only newly managed resources. On failure block new launches
and isolate the affected guest. Preserve sanitized evidence. An authorized
administrator may stop only the matching managed unit after checking for
drift. Confirm no processes or mounts remain. Prefer reverting to a verified
disconnected image. Restore only recorded deployment-owned versions, keeping
confinement in force. Never globally disable AppArmor or security services,
purge accounts, recursively change ownership, delete volumes or reset other
units. Retain locked identities pending independent ownership review.
On ambiguity stop and seek approval. Verify unrelated state is unchanged
and repeat mandatory gates before resuming.

## Scratch mount acceptance and limits

The launcher requires a complete newline-terminated Linux mountinfo snapshot
from its own service namespace. It checks the visible root and parent tree,
unique numeric mount IDs, canonical decoded paths, device numbers and mount
options. Stacked paths, ambiguous parentage, malformed rows and any optional
propagation fields anywhere in this inventory block startup. This conservative
policy rejects shared and slave mounts, including master tags on unrelated
mounts, even on otherwise usable systems. PrivateMounts alone does not ensure
this layout. Validate the actual service namespace before release. If it is
incompatible, keep the service inactive and request separate policy review.
Never change host-wide propagation to satisfy this check.

Require exactly one nested mount under the read-only package, at the role's
scratch slot. Require the root of a fresh tmpfs, restrictive flags and a
device number unique across all visible mounts, including unrelated paths.
A changed mount ID or source label cannot hide a second view of that device.
Compare the kernel device number to the directory's lstat result. Retain the
existing ownership, emptiness, mode and capacity checks. Compare the entire
inventory byte for byte and the directory device and inode again before
loading application code. A mismatch aborts the run.

The mocked tests cover all roles, including the shared subtree alias,
other visible aliases, propagation, nested mounts, malformed input, device
mismatch and substitution between observations. They create no mounts.
A single visible root bind whose original is hidden can look independent.
Separate namespaces, other VMs and mounts hidden from the process cannot be
audited here. Privileged substitution between or after observations, reused
identities and a compromised administrator or kernel remain risks. This
check cannot establish kernel or cross-VM isolation. Require independent
trusted supervision of fresh per-service tmpfs creation, private propagation,
no outside aliases, stable mounts throughout execution and teardown. Retain
all parser, system-manager and disposable guest enforcement gates above.
