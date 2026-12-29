# Phase 3D.2a · disconnected Hyper-V planning

Baseline `20ab3b12bbfcb6ba3545b7d81671dd800cd86f35`. Synthetic review only.
No apply path, guest installer, network policy, switches, media, changes to
host controls or production activation. The outputs are declarative desired
state, not cmdlet parameter splats. No plan grants authority to act.

## Offline use

From the repository root with Python 3.10+ and a standard account, use
these commands in a shell supporting input redirection.

    python3 -I -B deployment/hyperv/plan.py --profile 32 < deployment/hyperv/synthetic.json
    python3 -B -m unittest tests.test_hyperv_plan

Use only synthetic JSON on stdin (UTF-8, unique keys, 64 KiB maximum).
The fixture models an idle predeployment host. Profile 24 can use
24576 usable and 17408 free MiB, profile 16 can use 16384 usable and
11264 free MiB, both with 1024 MiB additional startup overhead. Existing
usage plus the overhead must fit the Windows budget. Provide the worst
expected overhead across stages. Disk free space refers to dedicated
capacity after backup reservations. Four logical processors and 200 GiB
are preliminary screening floors. Verify real capacity separately.

The default models an isolated infrastructure VM. To omit it, both
--external-broker and a synthetic externalBrokerVerified value of true
are required. This only changes RAM and inventory. No network is created.
All roles require off state, Generation 2 Linux Secure Boot, fixed memory,
no automatic start, checkpoints, NICs, integration services, enhanced
sessions, clipboard, shares, redirects, host sockets, nesting or passthrough.
Empty lists mean affirmative absence, never platform defaults. Verify
after creation before any boot. Abort if per-guest policy is unavailable.
Never change host-wide settings to satisfy the template. Analyzer disks
represent separate OS, public and private volumes. No disk is attached here.

The transitions describe a future synthetic exercise, never an automatic
boot sequence. Seal and close export, stop outgoing roles, destroy the
disposable validator after its single batch, verify released RAM and
fresh prerequisites, then consider the listed starts. Retain running roles
only where listed. Shut down the final Analyzer. Require separate approval
before every privileged action, VM or disk change, launch or removal.
See [memory and rollback rules](../../docs/HOST-COMPATIBILITY.md).

## Inspecting a synthetic deployment

With --inspect-config add inventory beside host in the input. Supply a
synthetic deployment UUID, a ledger mapping role names to unique VM UUIDs,
and observed keyed independently by those VM UUIDs. Use canonical lowercase
UUIDs. Each observation contains exactly deployment, createdHere=true,
exclusive=true and vm (the observed settings in the same shape as the
corresponding vms output). Require every role. No extra or missing settings
are accepted. reservedNameCollisions counts conflicts outside the approved
ledger. Capacity inputs still describe the stopped state.

--rollback-review accepts the same shape for a nonempty managed subset,
including partial provisioning. It checks every supplied object before
returning review-only unregister proposals by ID. Keep all disks. Never
infer ownership from a name, reset global settings, remove shared resources
or act on drift. The mock ledger cannot authenticate ownership. Actual
rollback needs independently protected creation receipts, a fresh complete
inventory, dependency and attachment checks, verified backups, comparison
of unrelated state and explicit administrative approval. No actual
unregistration is implemented. See tests/test_hyperv_plan.py for examples.

## Windows inspection boundary

Test-HostCompatibility.ps1 defaults to a dry-run message without host
queries. Future local inspection requires separate owner permission,
-Inspect and -VolumeLetter for one fixed local volume. Use a trusted
Windows PowerShell session without profiles. Elevated sessions additionally
require -AuthorizeElevatedRead. Never auto-elevate or relax execution policy.
Hyper-V, TPM, Secure Boot and BitLocker queries can require independently
authorized administrative read access. Errors block inspection. Output is
aggregate capability evidence only, never a deployment permit. The planner
rejects real observation reports. Never relabel observations as fixtures.

CPU flags can be masked by a running hypervisor. Unknown or false values,
unsupported SKUs, name collisions, missing tools and incomplete evidence
require manual resolution before proceeding. Check build servicing,
firmware, TPM version, recovery, storage type, time, integration restrictions,
key provider and isolation separately. No personal files or credentials
are needed. Keep actual observations out of Git.

Cloud coverage includes model checks and a static PowerShell source test.
No Windows parsing, cmdlet execution, VM creation or isolation proof is
implied. [Deployment controls](../../docs/DEPLOYMENT.md) and all actual
[host gates](../../docs/ISOLATION-TESTS.md) remain pending. Keep every
role disconnected and production disabled.

### Status-only inspection and mandatory Windows gate

The two local CIM queries select fields in WQL at the source. Win32_Tpm
returns only IsEnabled_InitialValue and IsActivated_InitialValue for the
combined tpmInitiallyEnabledAndActivated observation. These initial flags
cannot prove current TPM readiness, so tpmReady always reports UNKNOWN.
Win32_EncryptableVolume selects only ProtectionStatus and ConversionStatus
for the validated single-letter local drive. encrypted is true only for
protection on and fully encrypted (both 1). No owner authorization,
recovery passwords or key protectors are requested. No broad fallback exists.

Provider failure, ambiguous counts, missing fields, unexpected types or
unknown status codes leave the affected observation UNKNOWN. Never treat
that string as a truthy approval. Only explicit boolean true can satisfy a
required prerequisite. Inspection never authorizes deployment. Resolve TPM
readiness separately through an approved status-only mechanism before use.

The script suppresses diagnostic streams, emits no provider objects or
raw exception details and writes no logs. Do not export session error
history or transcripts. System logging and provider internals are outside
script control. Keep existing host security and auditing enabled.

Mandatory before deployment under separate approval on disposable Windows
test infrastructure: parse and run in a clean trusted PowerShell session,
verify dry-run and privilege gates, local provider projections and returned
types, blocked access, absent or ambiguous results, and output and diagnostic
redaction using synthetic fixtures. Confirm no secrets are requested or
exposed, no remote calls occur and no settings change. Static tests cannot
certify these properties. Any unverified gate keeps deployment blocked.
