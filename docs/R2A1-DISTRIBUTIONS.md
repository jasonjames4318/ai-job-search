# R2a.1–R2a.2 · Offline role distributions

Development-only F2 packaging for the [R1.4 decision](R1-4-DECISION.md).
Use a trusted Linux checkout of the reviewed sources. The builder is a
development tool and stays outside every image. Only synthetic tests are
authorized. Existing deployment templates do not authorize these layouts.

## Manifest

The explicit tuples in [runtime_dist.py](../tools/runtime_dist.py) are the
machine-readable allowlists. Each includes a generated launch.py, LICENSE, apps/__init__.py and
apps/runtime.py. All roles include the two contract files
under apps/transfer. Counts include the license.

| Role | Files | Additional contents |
|---|---:|---|
| collector | 24 | Collector demo and export, two configs, tools package marker, offline discovery and pure helpers |
| analyzer | 17 | Analyzer demo, ranking, skill gaps, market analysis, quarantine checks, synthetic config, domain rules and geography |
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

## R2b synthetic discovery

Use the Collector build, permissions and external network denial above.
From a development checkout generate one fixture with
`python3 -B -m tests.synthetic_pages 100 > pages.jsonl` (or 1000).
Place only the data file in the provisioned Collector slot. Use separate
empty slots for independent demonstrations. Run under the same supervisor:

    /opt/python/bin/python3 -I -S -B /opt/roles/collector/launch.py --offline --discover --as-of 2026-03-30

Optional slot file `preferences.json` can narrow the existing engineering
screen. Omit it for all 14 countries. Example:

    {"countries":["IT","DE"],"priorities":{"DE":2},"titles":["Power Electronics"],"keywords":["IGBT","SiC"],"sectors":["industrial"],"days":30,"max_years":3,"employers":["Synthetic Workshop"],"sources":["employer","greenhouse","lever"]}

Lists match any entry within each filter. Titles use substrings. See
`config/search/international.json` for sector keys and country defaults.
Priority 1–4 affects ordering. Freshness covers 1–30 days including the
replay date and experience ceilings range from 0 to 3 years. Missing
dates stay unverified. Evidence snippets require human review.

Each UTF-8 JSON line represents one synthetic detail page (see
`tests/synthetic_pages.py`). Supply employer JobPosting JSON-LD HTML with
a listing URL and optional application URL, or a Greenhouse or Lever
posting with explicit employer and country. Use only synthetic .invalid
links. No URLs are followed. Limits are 1,000 pages, 32 KiB per line
and 8 MiB per file. Use one writer and advance dates chronologically.

Inspect `runs/YYYY-MM-DD/` for jobs, events, summary and incremental state
(JSON). Repeat dates require identical results. Identity combines employer,
country, host and requisition or canonical listing URL. Cross-host matches
need review. State tracks observed versions and explicit deadlines.
Absence alone never proves expiry. Preserve earlier snapshots for history.
Treat all output as untrusted text, never executable HTML.

Optional records.json contains only eligible new or changed Demo records
for the existing unsigned input contract. Replay midnight UTC represents
synthetic retrieval. Off-host applications, ambiguous IDs and unverified
evidence stay local. Keep signing, validation and SQLite import separate.
No production authorization, network enablement or change to F2/F3
assumptions, F6 or other deployment gates follows from these demonstrations.

### Application destination conflicts

Compare exact decoded URL strings within the vacancy identity above. Never
strip query parameters, decode escapes or collapse paths. Missing links
supply no evidence. At least one currently accepted observation must supply
the sole known destination. Different destinations, even from filtered
observations or earlier runs, persist as a conflict. The job then has
`application_conflict=true`, a null application and unverified status.
No new transfer is emitted for it. Inspect `destinations`, dated provenance
and excluded events for the URLs, sources and input hashes. Exact comparison
can flag benign link changes. No automatic resolution or cross-host matching
is attempted.

Keep the complete run history. Legacy state without destination evidence
fails closed. Preserve the old slot and replay original inputs in date order
in a separate protected slot before relying on new results. If inputs are
missing, leave affected history pending review. Older exports and already
imported records remain unchanged. A later conflict cannot revoke signatures
or recall imports. Withhold earlier batches and independently review affected
records before reuse. Local history still requires external integrity protection.

### Retained history checks

Keep the Collector slot's history.jsonl together with every dated run,
including unsigned records.json when produced. Each line records a run
date and SHA-256 checksums of the complete snapshot. Before processing,
discovery checks the entire sequence and compares cumulative destinations
from job provenance and events against each snapshot's state, conflict
flags and selected applications. Empty evidence is valid only when no URL
was ever observed. Inconsistency stops the whole run before new export.
Older runs without receipts require the controlled replay described above.

Use a single writer. A crash between receipt replacement and snapshot
publication can leave the slot blocked. Preserve it for review and restore
a complete independently verified backup. Never discard a conflicting
snapshot, regenerate receipts to clear errors or restart with an empty slot
to resolve a discrepancy. The 8 MiB per-file limit includes the receipt file.
Checking history costs time proportional to retained snapshot data.

These are local consistency checks. Checksums do not authenticate the writer.
Coordinated edits, deletion of all evidence or rollback of the history and
snapshots together can look like valid history or a fresh slot. Production
requires independently protected storage, a trusted record of the latest
accepted state and controlled recovery with rollback detection.

## R3.1 offline synthetic ranking

The Analyzer alone runs matching. R2b discovery keeps its existing
engineering screen. The ranking engine accepts new domain keys in
config/domains.json without Python changes. Copy a domain, specify literal
terms, aliases and one-way skill substitutions, validate and rebuild.
The initial power titles follow R2b. Country priorities come directly from
config/search/international.json. Terms and experience policy are shared.
No candidate data belongs in these configurations.

1. For a synthetic run, a trusted operator must obtain a closed, consistent
   jobs.sqlite from the separate verified Importer after successful signed
   import. Use a standalone clean snapshot without sidecars. Preserve batch
   row order. Separately authenticate the snapshot and pin its SHA-256 in
   snapshot_sha256 in the protected build input config/domains.json before
   building and sealing the Analyzer as above. Default null disables ranking.
   Never take a pin from supplied media or trust a self-hashed database.
   The integration test provisions its own ephemeral signed synthetic import.
2. Stage only that snapshot as imported.sqlite and a separate profile.json
   in the Analyzer slot (0700, files private). Keep the original importer
   store inaccessible. Example synthetic profile:

       {"synthetic":true,"domain":"power","skills":["SiC","Simulink"],"years":2,"qualifications":["Bachelor"],"languages":["English"],"authorized":["IT"],"denied":["GB"],"salary":{"currency":"EUR","annual":40000}}

   Use null for unknown years or salary. Empty authorization lists make no
   assertion. Select food or computing for the other examples. Use a separate
   protected slot per independent run. No account management is provided.
3. Under the same supervised, offline launch policy run

       /opt/python/bin/python3 -I -S -B /opt/roles/analyzer/launch.py --rank-demo

   ranking.json is created exclusively (0600). Treat all strings as inert,
   untrusted text. Keep results private. The reader checks pinned bytes
   before SQLite deserialization, verifies ordered batch digests and jobs.v1,
   and omits quarantined latest revisions. Limits are 64 MiB and 10,000 rows
   including revisions. It relies on trusted Importer custody for signature
   verification. Local digests cannot establish provenance or freshness.
   Current verification and later destination conflicts remain unknown.

Scores sum weighted evidence out of 100 without renormalizing missing
components. Coverage is the sum of known weights. Unknown earns no points
and remains null. Skill demand weights are 3 mandatory and 2 preferred. Substitutions
earn half and never fulfill mandatory requirements. Bare mentions, optional,
not-required and prohibited skills earn no credit. Prohibitions are flagged
for review and do not imply that knowing the skill disqualifies a candidate.

Literal multilingual terms use longest matches before alias resolution.
Qualifiers attach to individual skills or explicit lists using punctuation,
conjunctions and contrast terms. Read outward from each skill group.
Only adjacent qualifiers or configured literal linking phrases may attach.
An unrelated subject cannot serve as a link. A comma or conjunction stops
attachment except for coordinated skill lists and a final qualifier-only
correction. The "no ... required" form needs an immediately adjacent absence
term, the identified skill group and an attached mandatory term. A subject
outside the vocabulary can leave scope uncertain. Ambiguous attachment, uncertain negation
and contradictory demands leave the skills component unknown. Explicit
mandatory gaps remain visible even when the evidence conflicts. Each skill
lists observed qualifiers, demand, match type, weight and up to six short
excerpts (normalized for title and description). These are untrusted data.
Review complex alternatives, cross-sentence references, unfamiliar wording,
and negation outside the configured patterns manually. The rules cannot
establish complete linguistic scope. Multi-domain discovery remains incomplete.
Contradictory skills or multiple year estimates leave their component unknown.
A title match earns 70 role points, a keyword alone 35, and matching duties
add 30 when either matched. Industry and development are binary signals.
Only explicit comparable annual pay such as EUR 42000 annually is scored.
Qualification gaps are informational. Title exclusions sort last with no
score. Ties use coverage then source and requisition. Geography and eligibility
never change scores. Eligibility covers only explicit modeled statements,
not legal entitlement. Wording, negation, ranges, expiration, multilingual
coverage and withdrawal status require human review.

Reproduce with python3 -B -m unittest tests.test_ranking and
python3 -B -m benchmarks.ranking 100 (also 1000 and 10000) in the isolated
test environment. Benchmarks time snapshot checks and ranking separately.
The expanded Analyzer uses existing Python SQLite with deserialize support.
Refresh independent role dependency evidence and OS confinement before any
deployment. F6, historical rollback protection and all prior gates remain open.

## R3.2 private skill gaps

Use the same closed synthetic Importer snapshot, protected pin, offline
supervisor and independent private Analyzer slot as R3.1. No direct file of
vacancies or caller-supplied pin is accepted. Run on a private console:

    /opt/python/bin/python3 -I -S -B /opt/roles/analyzer/launch.py --gaps-demo

This prints individual gaps and market summaries and exclusively creates
gaps.json (0600). Keep console output private. Treat excerpts as untrusted
data. Use a fresh slot for another profile or run. For gap and integrated modes, the
R3.1 profile may also declare these optional fields:

    "missing_skills": ["PCB","GaN"],
    "proficiency": {"SiC":"basic"}

Omission never establishes absence. Transferable evidence indicates partial
coverage only. Direct matches concern declared skills, not validated ability.
Compare basic, intermediate and advanced only when both sides supply a level.
The initial controlled syntax is a complete English statement such as
"Advanced SiC required." Other wordings do not establish a proficiency gap.

Select the domain through profile.json. Title or domain keyword evidence
is required and excluded titles are omitted. Optional gap_filters.json
narrows the sample with any subset of these exact configured labels:

    {"countries":["IT","DE"],"roles":["Power Electronics Engineer"],"industries":["industrial drives"],"experience":["early","unknown"]}

Lists use OR within fields and AND between fields. Based on R3.1 parsed
years, entry means 0, early 1–3, experienced 4+, unknown missing or multiple.
Geography never changes the formula. Neither current status nor a representative
market sample is established. Review retrieval and publication dates and
later conflicts independently.

The latest accepted source/requisition records are grouped by exact listing
URL. Equivalent copies count once. Conflicting copies are omitted. Distinct
identities with different URLs can still overlap. Percentages use all selected
unique vacancies N, including those with no explicit demand. Empty samples
have undefined coverage. Coverage counts vacancies with at least one resolved
mandatory or preferred skill. An alias or repeated mention counts only once
per vacancy. Unknown, contradictory or ambiguous demands receive no credit.

Learning-priority weights are fixed in R3.2 and independent of configurable
ranking weights. Configurable learning weights remain a future enhancement.

For each actionable skill, divide these summed points by N (maximum 100):
30 per vacancy with resolved demand, 30 per mandatory gap, 20 per gap in
a configured title, and 20 per explicit absence or proficiency shortfall
(10 per transferable match instead). A missing or transferable candidate
skill can still have unknown proficiency. No proficiency is inferred.
Priorities include contributing references and numerators. Ties use canonical
skill names. These are sample-specific learning priorities, not predictions.

Reproduce with python3 -B -m unittest tests.test_gaps and
python3 -B -m benchmarks.ranking --gaps 100 (also 1000) in the offline
development harness. All earlier production and dependency gates still apply.

## R3.3 historical sample and advertised compensation

Use the R3.1 supervised Analyzer with the same protected, pinned, closed
synthetic Importer snapshot. No profile is read. In a fresh private slot run

    /opt/python/bin/python3 -I -S -B /opt/roles/analyzer/launch.py --market-demo

This prints a summary and exclusively creates market.json (0600). Keep
reports private and treat all evidence as inert, untrusted text. Optional
market_filters.json accepts any subset of these exact, case-insensitive lists:

    {"domain":["power"],"country":["IT"],"region":["Lombardy"],"industry":["industrial drives"],"role":["Power Electronics Engineer"],"experience":["early"],"employer":["Synthetic Workshop"]}

Lists use OR within dimensions, AND across dimensions. Use domain keys,
titles, industry labels and R3.2 experience bands. Region needs a labeled
location segment such as "Milano, region: Lombardy". Unlabeled locations
are not geocoded. The existing quarantine permits one synthetic employer.
Multiple domains may match a listing. Role and industry filters must match
within a selected domain. No ranking score or private eligibility is used.

Sample size counts unique in-scope listings after R3.2 reconciliation.
Repeated exact listing URLs with inconsistent fields are omitted. Different
URLs and identifiers can still conceal duplicates. References are source/req.
Percentages use each group's stated parent denominator, including rows with
missing evidence. Zero denominators give null. Dimensions may overlap.
Condition counts are conservative literal statements from supported imported
fields, never legal conclusions. Unsupported or conflicting phrases can be
unresolved. Free-text contradictions outside the grammar may escape detection.

Monthly distributions separate posting dates from UTC retrieval dates on
the latest retained revisions. Different retrieval months for equivalent
duplicates are unresolved. Missing dates are never imputed. No time series
of complete inventories, growth rates or current demand is implied.

Compensation uses whole statements. Each vacancy reference retains its
structured field, relevant description excerpts, classification and whether
it contributes to numerical statistics. Only strict salary fields such as "EUR 42000 annually gross base" or
"CHF 60000-75000 per year gross total" enter calculations. Positive integer
amounts, supported currency codes, explicit hourly/weekly/monthly/yearly
periods and optional tax then basis labels are required by the grammar.
A supported dimension pair can precede the amount. Matching descriptions
may fill missing labels when amounts and units agree. Conflicting explicit
labels block aggregation. Missing labels remain unspecified. No conversions.

The pinned vacancy stays intact. The report retains the original salary
and description under the vacancy reference, with review reasons. Before
parsing, remove only complete recognized non-pay sentences (such as
language conditions and duties with a closed vocabulary). Keep all unknown
prose, detached qualifiers and competing claims. The structured offer and
remaining description must each fit both limits of 16 nonempty line or
bullet fragments and 256 normalized characters. Whitespace-only fragments
do not count. Exceeding either limit makes the offer ambiguous, even for
long unrecognized prose. No shortened window is retried. The report can
therefore contain the full untrusted description. Keep it offline.

Points and ranges require a matching complete descriptive offer. Neither
field alone suffices. Wrapped offers may match as a whole. Separate claims
are reconciled, skipping only recognized non-pay statements. Unexplained
fragments prevent numerical inclusion. This intentionally reduces coverage
and can bias the sample toward short, repetitive postings.
Existing import and quarantine rules still apply. Point medians and range
endpoint medians are separate. Unsupported, reversed or conflicting amounts
do not contribute. Bounds retain only the stated endpoint. Bound,
conditional (including alternatives and variable pay), ambiguous,
contradictory and missing counts remain separate from points and ranges.
The unresolved subtotal covers conditional, ambiguous and contradictory
evidence. All shares use the selected parent population. The vocabulary covers
selected English, Italian, German and French qualifiers, with English period
labels. One comma may group thousands. Unsupported formats, distant
qualifiers and unrelated money references can cause missed evidence or
conservative exclusions. These checks do not interpret arbitrary prose.
Small samples (under five) are flagged. Skill tables use
resolved mandatory or preferred demand and show descriptive pay groups only.

Offline tests use tests.test_market. Run python3 -B -m benchmarks.ranking
--market 100 or 1000 in the isolated harness. All production gates remain
open, including dependency review of the expanded standard-library usage.

## R3.4 integrated offline intelligence

Use the R3.1 protected synthetic snapshot deployment and a fresh private
Analyzer slot per run. Supply imported.sqlite, profile.json (including its
domain and optional R3.2 fields) and optionally gap_filters.json as in R3.2.
Only these shared filters apply. Separate market_filters.json is ignored.
Run on the private console under the same offline supervisor:

    /opt/python/bin/python3 -I -S -B /opt/roles/analyzer/launch.py --intelligence-demo

The console previews five rankings and five gaps by reference. The exclusive
0600 intelligence.json (synthetic.intelligence.v1) includes the snapshot
digest, weights, full rankings, gaps and profile-independent market sample.
Join by source/req within that snapshot. All three sections must agree on
the selected references. Market evidence retains raw pay. Ranking only
considers R3.3-confirmed annual points with unspecified tax and basis that
R3.1 can compare. A missing ranking salary can mean excluded evidence.
Keep the entire report and console private. Historical and selection-bias
warnings apply. No live verification or production authorization is added.

For one synthetic process per size use python3 -B -m benchmarks.ranking
--intelligence 100 (or 1000 or 10000). Total time covers pinned reading
through JSON and text rendering, excluding fixture setup and output I/O.
Linux peak RSS includes signed fixture setup. This is not a VM memory bound.

## R4.1 static offline dashboard

Use the same sealed Analyzer, synthetic profile, filters and pinned closed
Importer snapshot as R3.4. After --intelligence-demo, run the following
from the preprovisioned analyzer-data sibling of the sealed analyzer
installation. The private input slot remains inside the role and cannot
serve as the external export directory. The trusted launcher location
fixes the export path. Neither arguments, environment variables nor the
working directory select it. With the example layout, use an empty
/opt/roles/analyzer-data owned by the runtime user (0700) under the
protected, runtime-unwritable /opt/roles parent.

    cd /opt/roles/analyzer-data || exit 1

    /opt/python/bin/python3 -I -S -B /opt/roles/analyzer/launch.py --dashboard-demo

The Analyzer regenerates the canonical synthetic.intelligence.v1 bytes
from the approved inputs and requires the saved intelligence.json to match
exactly, including formatting. It renders from the verified in-memory
reference. An edited, stale, malformed or unsupported file cannot supply
display values. Equivalent reports do not establish profile identity.
Use a separate private slot and output directory for each profile.

Open dashboard.html (0600) only in an approved offline viewer. This file
contains private results even when sections are collapsed. It has no scripts
or remote assets. Local fragment links, disclosure controls and operating
system color preference work without a server. Scores are grouped for
display only. The list shows country, explicit region and city where supported,
raw advertised pay and inert source/application references. The schema
contains no candidate name or current verification guarantee.

Export rejects linked path components and repository, Git metadata and
runtime markers in ancestors, including bare repository markers. An empty
read-only-mode directory mounted over .git is treated as a sandbox mask.
Ambiguous markers can reject legitimate layouts. Only owned 0600 regular single-link dashboard versions are allowed.
A private staging file is flushed and linked exclusively under the verified
directory descriptor. An interrupted export may leave a pending file or
extra link. Stop and review those privately before retrying. Never overwrite
an earlier report. The filesystem must support hard links and directory sync.
These application checks cannot establish filesystem isolation or detect
every bind alias, hidden repository or privileged mount substitution.
Independently enforce read-only code, dedicated private storage, protected
parents and stable mounts throughout validation and writing. Prevent
concurrent renames and sharing. Require an isolated viewer without network,
extensions or sync. Browser behavior, filesystem races and deployment
permissions require independent validation. Refresh the Analyzer inventory
(including standard-library html and base64) before deployment. All prior
production gates remain open.

## R4.2 offline selection

Without dashboard.json the original R3.4 and R4.1 commands and filenames
still apply. For numbered synthetic profiles, place dashboard.json beside
imported.sqlite in the existing protected Analyzer slot. Example:

```json
{
  "profile": 1, "domain": "power",
  "filters": {
    "country": ["IT", "DE"], "min_score": 30, "min_coverage": 40,
    "as_of": "2025-01-01", "max_days": 30
  },
  "sort": "published", "direction": "desc"
}
```

Use profile-01.json for slot 1. Example synthetic input:

```json
{
  "synthetic": true, "domain": "power", "skills": ["SiC", "Simulink"],
  "missing_skills": ["PCB"], "years": 2, "qualifications": ["Bachelor"],
  "languages": ["English"], "authorized": ["IT"], "denied": [], "salary": null
}
```

For slot 2 use profile-02.json with domain food, skills ["HACCP"] and
missing_skills []. For slot 3 use profile-03.json with domain computing,
skills ["SQL"] and missing_skills []. Select the matching integer (1–99)
and exact domain together. Missing or mismatched numbered profiles fail.
No other profile is loaded. These slots are for one trusted operator,
not an access boundary between users. Protect the whole private slot.

1. Run --intelligence-demo as above. This creates intelligence-01.json
   exclusively. Optional gap_filters-01.json sets the analytical population
   as in R3.2. Unnumbered files are ignored in numbered mode.
2. Run --dashboard-demo from the fixed analyzer-data directory.
   Each export rechecks the canonical report and creates dashboard.html,
   then dashboard-000002.html and subsequent versions. There is no
   automatic cleanup or overwrite.
3. Edit list filters or sorting and repeat step 2. Change the profile,
   snapshot or analytical settings only with a fresh matching report.
   With a new slot repeat step 1. The dashboard identifies the synthetic
   slot. JSON remains v1 and does not identify a person.

Only Opportunities is narrowed. The other six sections, including the
overview's top result, describe the full selected analytical sample.
A filter is not a privacy redaction. Matching is case-normalized, OR within
each nonempty list and AND across fields. Omit filters for all results.

- city matches explicit "city: Milano" or "Milano, region: Lombardy"
  locality notation. Use the original spelling, without geocoding.
  Optional prefer is an ordered list such as ["city:milano","region:lombardy",
  "country:it"]. First match takes priority over normal list sorting.
  Missing sort values stay last. Scores, eligibility and samples do not change.
- country, region, industry, role and experience accept lists. Use the
  configured country codes, explicit region labels, domain industries and
  titles, and entry, early, experienced or unknown. Region is not inferred.
- authorization and sponsorship use the market engine's explicit phrases
  (e.g. "right to work required", "visa sponsorship available" or
  "no sponsorship"). work_authorization is the profile's country status
  (confirmed, ineligible or unknown). None changes overall eligibility.
- compensation accepts usable (points and ranges), upper_bound, lower_bound,
  conditional, ambiguous, contradictory or missing. Unknown includes
  missing, ambiguous and contradictory. Other list fields also accept
  unknown for unavailable evidence.
- min_score and min_coverage are inclusive integers from 0 to 100.
  publication accepts dated or unknown. Supply as_of (YYYY-MM-DD) and
  max_days (0–36500) together for inclusive publication age. Future and
  undated records are excluded by this window. No system clock is used.
- sort accepts score (default), coverage, published, region, country,
  company or title. direction is desc (default) or asc. Unknown sort keys
  come last in either direction and ties use ascending vacancy reference.
  List filtering and sorting treat missing values, blank text and the
  whole marker "unknown" alike after case and whitespace normalization.
  Zero and longer names such as "Unknown Valley" remain known. These
  display rules leave the canonical report unchanged. Pay sorting is unsupported.

All interaction occurs before rendering. HTML adds no scripts or storage.
Existing browser history, cached copies and downloaded files still require
an independently isolated viewer and private storage. All prior gates apply.

## R4.3 synthetic offline control panel

Use the sealed Linux Analyzer with an approved synthetic Importer snapshot,
the R3.1 protected pin and the R4.1 private output directory. The shipped
null pin prevents generation. The panel cannot set a pin or choose a path.
Only an independently confined, private local display is suitable. From the
private analyzer-data directory under the same restricted supervisor, run

    /opt/python/bin/python3 -I -S -B /opt/roles/analyzer/launch.py --panel-demo

1. Choose a numbered slot and Load / new. Loading discards unsaved edits.
   Use an empty slot for a new domain. Enter only synthetic values. Examples
   are power with SiC, food with HACCP and computing with SQL. Use country
   codes such as IT, DE. Leave unknown fields blank. Enter skills as lists
   separated by commas. An existing proficiency map is preserved and checked.
2. Use Opportunity filters and Evidence & order. These affect the historical
   list only. They never configure collection. The optional analytical
   gap_filters-NN.json remains unchanged. The panel edits single selections
   for the dropdowns. Clear a filter by choosing the blank entry.
3. Save profile & filters, then Generate dashboard. The active dashboard.json
   is shared across slots. Changing slots starts with empty list filters
   unless that slot is active. Profiles are versioned by slot. Canonical
   reports include the validated profile revision in the filename
   (intelligence-NN-DIGEST.json). Slots assume one trusted operator.
4. Open the reported HTML version manually in the approved offline viewer.
   Saving profile edits selects a separate canonical report. List-only changes
   reuse the same verified report. Archive stale JSON privately when upgrading
   report format, changing analytical filters or replacing a snapshot.
   The panel never deletes or replaces an existing report. It creates a missing report through R3.4
   and verifies the canonical bytes again through R4.1.

Use 0700 private directories and 0600 input files under the restricted
account. The panel can load a legacy numbered profile. Review both fields
and filters before explicitly saving it. Panel generation requires that save.
The first save adopts dashboard.json as a commit record. After adoption
use the panel for changes, including when using the integrated CLI.
The record contains validated settings and a slot-to-version map. The
panel writes a private .panel-pending marker and stages a new immutable
panel-profile-NN-DIGEST.json before switching dashboard.json atomically.
Only the commit record selects a version. The panel syncs files and
directory entries and clears the marker last. Old profile versions are
retained and must be protected like the current profile. Include them
in private backups. Checksums bind slot, profile content and settings for
consistency only. They do not authenticate files or prevent whole-state
rollback. Require a local filesystem with atomic replacement, hard links
and directory fsync. Prevent concurrent writers and filesystem substitution
through OS policy. No multi-user isolation.

**Explicit recovery after an interrupted save**

1. Stop all writers. Archive the entire private slot, including hidden files,
   in protected storage. Never discard an interrupted edit or merge fields
   from different versions. Do not remove the marker to bypass a warning.
2. Check the last confirmed dashboard.json and referenced profile files
   against a known-good private backup. If the committed pair is confirmed
   intact, retain it and move .panel-pending into the protected archive.
   Otherwise preserve the damaged slot and restore the complete confirmed
   backup into a clean slot. For an interrupted first save without a backup,
   preserve the slot and start a fresh private deployment from approved
   inputs, then explicitly re-enter and save the profile and filters.
3. Restart, load and verify the intended slot, domain, skills and filters
   before generating. The panel and integrated CLI refuse pending or
   inconsistent managed state. Never reuse stale report files as recovery
   evidence. If the intended pair cannot be confirmed, keep export blocked.

Only --panel-demo starts Tk. Headless CLI modes do not load Tk. This adds
tkinter/ttk, _tkinter, native Tcl and Tk, their startup scripts, themes,
fonts and local display libraries to the optional Analyzer review scope.
Cloud observations used CPython 3.12.14, Tcl 9.0.4, Tk ABI 9.0,
libtcl9.0.so and libtcl9tk9.0.so, libc, libm, libdl, libpthread and the
Linux loader. This list is not a verified native dependency closure.
Independently authenticate and pin the full GUI runtime, including delayed
loads and script paths, before deployment. Retain all F6 and OS gates.

Require a clean supervisor environment, isolated non-forwarded local X
display with dedicated authorization, no other clients or shared clipboard,
trusted read-only resource directories and external network/process denial.
A local DISPLAY string does not prove isolation. Tk is an interpreter.
Removing send and exec after initialization is defense in depth only.
Verify native initialization, actual window behavior, permissions and
confinement on the intended guest. Do not relax the headless policies.

### V1.0 experience screening

Use the Collector status and experience excerpt with the original description.
A supported in-range threshold passes the experience screen. A supported
mandatory minimum above the configured limit excludes the vacancy. Review
unclear, conditional, negated, preference-only, conflicting or borderline
evidence in jobs.json before relying on it. These cases do not transfer.
An explicit junior title with no duration evidence remains an entry-level
screening signal, with years unknown. It never resolves disputed durations.

Only supported year expressions supply numeric experience. Other duration
markers can separate a contract or training clause from an independent
requirement. They are never converted to years. Complex alternatives,
abbreviated lists, mixed units and unfamiliar wording can require manual
review. Retain the original offline fixtures for inspection.
