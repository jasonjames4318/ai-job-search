# R4.4.2a • Offline public-advertisement acceptance

Development exercise only. No fetching, account access, production trust or
private profiles. The ordinary demo still requires its own Demo host and feed.
Do not collect public ads until separately authorized.

## Rehearse with the synthetic template

Use the trusted project root, an unprivileged Linux account, the approved
CPython layout, existing cryptography and libseccomp, and a disposable
network-disabled environment with no secrets or shared private files. Run
from a clean trusted shell. Use a private, isolated temporary filesystem.

    ROOT="$PWD"
    umask 077
    INTAKE=$(mktemp -d /tmp/career-input-XXXXXXXX)
    cp tests/acceptance-fixture.jsonl "$INTAKE/ads.jsonl"
    chmod 600 "$INTAKE/ads.jsonl"
    cd "$INTAKE"
    python3 -I -S -B "$ROOT/tools/acceptance.py" --offline --mode fixture --as-of 2026-03-30

The template is a synthetic test vacancy. Do not change its label to public.
The default demo, acceptance.fixture.jobs and acceptance.public.jobs have
distinct host, schema policy, database, report and signed feed identities.

## Future authorized manual sample

In a fresh private 0700 intake directory outside Git, prepare ads.jsonl (0600).
Use the same keys as the template, one UTF-8 JSON object per line. Supply
public data only with mode "public". Transcribe the exact original wording
as plain text, including qualifications, limitations and compensation clauses.
No raw pages, scripts, personal contacts, cookies, tokens, tracking links,
account-dependent URLs or pasted credentials. Omit an ad if a safe and
faithful transcription is impossible. Keep approved original evidence outside
the application for independent comparison. No source-specific API is used.

| Required key | Evidence |
|---|---|
| source, company | One exact pair from the table below |
| req | Original stable requisition ID, 1–128 ASCII letters, digits, dot, underscore or hyphen |
| title, location, country | Original title and location, two-letter country code |
| listing, application | Exact public HTTPS detail and application URLs on the designated host. Use null for missing application |
| retrieved | Actual capture time in UTC, YYYY-MM-DDTHH:MM:SSZ |
| published, deadline | Explicit dates YYYY-MM-DD or null. Never substitute update or capture times |
| description, salary | Original plain description and exact advertised pay excerpt contained in it, or null salary |
| mode | public for reviewed public evidence, fixture for the isolated synthetic test |

Direct employer allowlist from the existing registry. This narrow policy
does not establish that a website or particular posting is authentic.

| source | company | exact host |
|---|---|---|
| Danfoss | Danfoss | jobs.danfoss.com |
| AVL | AVL | jobs.avl.com |
| AVL | AVL Software and Functions GmbH | jobs.avl.com |
| ZF | ZF | jobs.zf.com |
| Hitachi | Hitachi Global | careers.hitachi.com |
| Hitachi | HITACHI VANTARA LLC | careers.hitachi.com |
| Schaeffler | Schaeffler | jobs.schaeffler.com |

Keep the advertised legal name exactly as listed, including case. Public
intake requires an assigned uppercase ISO 3166-1 alpha-2 code. Outside IT,
CH, DE, NL and AT, the original line stays in ads.jsonl and comparison.csv
records its number and digest as excluded for outside geographic scope.
Those rows cannot enter the signed payload. Conflicting evidence can still
hold a related in-scope observation for review. The 14-country transfer
policy and demo and fixture restrictions are unchanged.

Do not change employer names, destinations or evidence to fit these rules.
External ATS destinations, unlisted employers and unsupported identifiers
require separate review outside this intake. No redirects, URL expansion,
DNS lookup or page rendering. Target 30–50 observations across IT, CH, DE,
NL and AT. Use the existing 30-day and 0–3-year screening rules. Limit
1,000 lines, 32 KiB per line, 16 KiB description, 8 MiB input and payload.
Invalid structure, host, date format, or size rejects the run. Review the
indicated line or file before retrying. Never treat a partial run as complete.

From the trusted project root, with the approved file already prepared,
set INTAKE to its absolute directory and AS_OF to the agreed ISO cutoff date.

    ROOT="$PWD"
    cd "${INTAKE:?approved private input directory required}"
    python3 -I -S -B "$ROOT/tools/acceptance.py" --offline --mode public --as-of "${AS_OF:?ISO date required}"

The supervisor prints a fresh private run directory. In a separate trusted
offline terminal set RUN to that directory. Use an inert text viewer.
1. Compare ads.jsonl and validated.json against the approved originals.
   Check source, requisition, destinations, dates, wording, duplicates and
   exclusions. Compute `sha256sum "$RUN/validated.json"` and enter only that
   approved digest at the signing prompt. Cancel on any discrepancy.
2. The separate issuer signs immutable validated bytes with a fresh in-memory
   Ed25519 key. The public key travels to the Importer outside transfer media.
   The Importer rechecks the signed bytes, applies quarantine and SQLite
   replay checks, and verifies that the same batch cannot be imported twice.
3. Review the closed Importer snapshot. Compute
   `sha256sum "$RUN/importer/.job-private/components/analyzer/public-public/jobs.sqlite"`.
   Enter its approved digest at the second prompt. The restricted Analyzer
   is built with that pin and the fixed two-year synthetic Power Electronics
   profile. Fixture mode alone automates these two rehearsal decisions.

## Incomplete observations

Use explicit nulls for missing optional evidence. Supplied URLs and dates
still undergo validation. A missing application URL leaves application
readiness unavailable. A supplied destination remains unverified. Undated
records count in the historical sample but never in dated counts or
freshness-filtered results. Uncertain experience stays in the description
for review without a scored threshold. Expired, stale and excessive
mandatory experience exclusions still apply.

In comparison.csv, accepted means included in analysis. The reason
“analyzed for manual review” flags incomplete evidence or unknown eligibility.
Neither a score nor inclusion confirms current availability or readiness.

## Review and disposal

Check for receipt.json and successful exit. comparison.csv joins each input
line to its SHA-256 (without line terminator), disposition and reason. Use
ads.jsonl for original text. Conflicts on a listing or source/requisition
are held. Cross-host and semantic duplicates need manual review. Include
previous evidence in the same complete sample. Runs do not share conflict
history, signing keys or replay databases. Never combine independent runs
as one market sample. If nothing transfers, only the comparison and intake
receipts are needed and there is no dashboard.

Review analyzer/.job-private/components/analyzer/intelligence.json and
analyzer-data/dashboard.html offline. No browser opens automatically.
A quarantined or screened-out row cannot supply analytical evidence.
Current availability and entitlement remain unverified. Keep all files
outside Git. Dispose of the complete private run environment after review.

The supervisor and source tree are trusted. Child interpreters use fixed
instructions, isolated startup and role-specific verified imports. Network
syscall denial is inherited. Same-account processes, permissions and local
hash checks do not establish OS role separation, independent provenance,
immutable media, protected approval authority or rollback protection.
Temporary runs retain files until disposal. Existing dependency review,
host isolation, signing custody, encrypted storage and production gates
remain open. No key or receipt here confers production authority.

Public intake retains the exact ads.jsonl bytes and hashes. Only the processing
copy of a public description may omit U+00AD. Salary excerpts must occur verbatim
in both versions. For changed lines, private normalization.json records the input
line hash, removal count, original one-based Unicode code point positions and
both UTF-8 description SHA-256 hashes. Other control checks remain in force.
