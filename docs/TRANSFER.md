# Phase 3C · Offline synthetic transfer

Baseline `aacb28e3c9f1ebe1028fdadeb7ea294f34db057b`. This is a library and
test harness. There is no production command, live adapter, private workload,
VM deployment, real key material or automatic feedback channel. Leave the
Phase 3B commands unchanged. Never use personal data.

## Reproduce

From the trusted checkout with Python 3.10+ and an existing maintained
cryptography installation supporting Ed25519 and public_bytes_raw (40+),
run these offline commands. The validation environment used Python 3.12.14,
cryptography 50.0.0 and SQLite 3.53.1. No model, Codex session, network
connection or account is required.

    python -B -m unittest -v tests.test_transfer
    python -B -m unittest tests.test_component_boundaries tests.test_analyzer tests.test_collector
    python -B -m unittest tests.test_discovery tests.test_list_portals tests.test_job_key tests.test_scrape_state tests.test_scrape_contract tests.test_scrape_provenance tests.test_security_guards
    python -B tools/security_guards.py
    git diff --check

The test orchestrator creates a fresh temporary tree and ephemeral in-memory
Ed25519 identity per test. It separately supplies the public pin to the
importer. No key is saved. The round trip expects one accepted record.
The mixed batch expects one accepted and eight held. Tests use current UTC
for validity and random batch IDs. Decisions for fixed input, state and time
use deterministic Python rules. Tests deliberately reseal invalid worker
outputs to verify importer rejection.

## Files and trust boundaries

Each isolated inventory includes its own copy of apps/runtime.py,
apps/transfer/contracts.py and package initializers. Never install the
entire checkout in a guest.

| Role | Additional modules | Inputs and outputs |
|---|---|---|
| Collector | apps/collector/export.py | Project a Phase 2 result with explicit original description, source and UTC retrieval evidence. Supply only public evidence. Missing required evidence blocks export. No changes to discovery reports. |
| Disposable worker | apps/gateway/validator.py | Validate one bounded bytes snapshot and return canonical bytes. No keys, disk writes, signing or external schema lookup. |
| Synthetic issuer | apps/issuer/seal.py and cryptography | Accept opaque bytes only after simulated worker success and approval. Hash and sign exact manifest bytes. Keep issuer and secrets out of both guests and worker. |
| Offline importer | apps/analyzer/{importer,public_store,quarantine}.py and cryptography | Read fixed media entries with a separately provisioned raw 32-byte public key. Verify first, then parse metadata and independently revalidate the hashed payload. Missing verification support aborts import. |

The tests model approval and worker success with booleans. They do not prove
operator approval or worker isolation. The test harness alone coordinates
the roles. Never take the pin, clock or issuer parameters from incoming data.
Both validators run the same policy independently, so implementation defects
can affect both. Keep trusted code, source rules and pins read-only.

## Wire policy

Only protocol 1, feed demo.jobs, schema jobs.v1, source Demo and exact HTTPS
host careers.example.invalid are accepted. New feeds including financial
schemas require separate review and explicit validators. Unknown feeds fail.
The only files are manifest.json, manifest.sig and records.json. Signature
is raw Ed25519 over manifest.json. The key ID is SHA-256 of the public bytes.
The manifest holds protocol, schema, feed, batch (32 lowercase hex digits),
sequence (positive signed 64-bit), created, expires, length, digest (SHA-256
hex of records.json) and key_id. UTC seconds use YYYY-MM-DDTHH:MM:SSZ.
The validity interval includes creation and excludes expiry, maximum 24 hours.

Use sorted, compact UTF-8 JSON as emitted by contracts.encode. No BOM,
trailing newline, duplicate keys, nonfinite or floating values. Payload
numbers are forbidden. The preflight scanner bounds raw bytes, depth,
record spans, record count, encoded string spans and structural tokens
before deserialization. Per-field limits use decoded UTF-8 bytes.
Follow the [architecture limits](ARCHITECTURE.md). Other text fields are
limited to 2048 bytes, req to 128 ASCII identifier characters and skills
to 64 labels of 128 bytes. The object contains only records. Each record
must include all REQUIRED and OPTIONAL names in contracts.py. Unknown
optional evidence is null. Dates use YYYY-MM-DD. A source and req pair must
be unique within a batch. Public URLs remain inert strings. The fixture
policy cannot verify that arbitrary text is public or truthful.

## Persistence and residual risk

The test root replaces the analyzer root with disposable storage.
The fixed path is .job-private/components/analyzer/public-demo/jobs.sqlite.
BEGIN IMMEDIATE serializes replay checks. Jobs, quarantine reason codes and
batch receipts commit together. Only rows with an empty quarantine value
are eligible for future use. New batches retain historical observations.
Do not render stored text directly or pass it to tools. Quarantine rules
are illustrative and imperfect. A signature proves provenance only.

The receipt table is local replay state. Protected audit logs, trusted
issuance counters, restore reconciliation, encrypted backups and key
management remain deployment gates. Never reopen imports after restore
until sequence state is reconciled. The simulator trusts its clock,
interpreter and administrator-controlled directories. It cannot stop file
replacement races, mount aliases, database substitution or same-user access.
Python checks do not enforce a one-way channel, immutable media, ACLs,
network denial, separate kernels or gateway quotas (256 MiB RAM, 30 seconds,
32 MiB scratch). Never mount untrusted media on the host. Require the
[security acceptance gates](SECURITY-ACCEPTANCE.md) before production.

## Media and database separation

Use an absolute, canonical local media directory. The importer checks the
media and public database directories before reading the package and again
before creating storage. It repeats the checks after directory creation
before opening SQLite. Database path lookup alone performs no writes.
Identical paths and containment in either direction fail. Existing prefixes
must resolve strictly without symlinks or reparse points. Only a missing
destination suffix may be reconstructed. Directory device and inode pairs
also detect aliases of an endpoint along the opposite ancestor chain.
Unavailable identities, resolution errors and ambiguous paths fail closed.
Pass canonical paths directly. Python Path objects can already have discarded
redundant separators or dot components before the importer receives them.

These checks assume stable directory identities. A process able to replace
a directory or change mounts between checks and use can race mkdir or
SQLite, including journal creation. Rechecking cannot undo a raced write.
Some filesystem aliases and remote mounts cannot be identified portably.
Require administrator-owned immutable ancestors, a fixed local read-only
media mount, a separate writable database volume, restricted mount privileges
and OS permissions denying writes to media. Keep production imports disabled.

### Separation test coverage (tests.test_transfer.Transfer)

| Requirement | Tests |
|---|---|
| Equal roots and both containment directions | test_identical_directories, test_missing_database_under_media, test_media_under_database |
| Relative paths, traversal, aliases and linked ancestors | test_media_aliases, test_linked_components |
| Uncertain canonical identity | test_canonicalization_failure |
| No writes on path rejection | All six rejection tests forbid mkdir and SQLite connection and compare tree metadata |
| New disjoint database and unchanged media | test_separate_new_destination compares every media file byte for byte |
