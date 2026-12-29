# Phase 2 discovery

Use the Phase 2 files on codex-migration. Run from the repository root with
Python 3.10+ and the standard library.
Use an isolated cloud checkout, synthetic configuration and no credentials.
Run only the tests below for a quick offline check.

    python3 -m unittest tests.test_discovery
    python3 -m tools.discover_jobs --all --as-of 2026-12-29 --output validation

The second command replays the prior local .job-private/phase2/dis and
detaildata snapshots only. Raw captures are private, untracked and excluded
from downloads. A fresh checkout needs an explicitly authorized live run.
The reporting window is the supplied offline --as-of date or current UTC day and the preceding 29 calendar
days using the date printed by the source. Save any reports before rerunning.
Outputs in reports/<output> are replaced. The default name is discovery. Choose a separate identifier for every independent history or experiment. Never commit them.

## Future authorized live sessions

Only use --live after explicit approval for public HTTPS in an isolated runner
with restricted egress. Review all source URLs and policies first. The client
uses GET, no redirects and per-host delays. It checks robots and pauses on
401, 403 or 429. Under a proxy, destination resolution and network isolation
depend on the runner. Do not mount credentials or relax sandbox defaults.
There is no scheduling, submission or account login.

    python3 -m tools.discover_jobs --live --country IT --region Lombardy
    python3 -m tools.discover_jobs --live --priority 2 3 --sector gate-drivers
    python3 -m tools.discover_jobs --live --country CH AT --days 14
    python3 -m tools.discover_jobs --live --all
    python3 -m tools.discover_jobs --live --due

Country selection filters the registry and returned records. Shared indexes may
cover multiple countries. Region and sector filters run after retrieval.
Edit config/search/international.json or pass a reviewed copy via --config.
Groups set order and interval in days. Technical highlights use skill or sector
counts independently. The target is informational. Live state records previously
seen IDs and refresh dates. A source with records in a country and no errors can mark that country refreshed even if other indexes failed. Region and sector runs do not advance country dates. Use explicit
country selection to retry. Keep separate output copies for different profiles.

## Interpretation

Inspect report.md, jobs.json or jobs.csv, excluded.json and source-coverage.json.
The registry is a selected subset of probes. Pages include indexes. Link matching
is bounded to 30 candidates per source, without pagination. Coverage is partial.
The adapters support JSON-LD, selected SAP microdata and Swedish JobTech results.
Markup changes, locale variations and missing dates may prevent extraction.
Experience, immigration, language and compensation fields are short evidence
windows, sometimes truncated. Unknown is never evidence of work permission.
Check salary text against structured metadata. Listing URLs are for review.
Application URLs are included only when exposed by a supported field.

Check fit means a title or experience pattern matched. It is not verification.
Manually confirm responsibilities, application availability, original posting
date and requirements on the employer site. Reposts may appear newer. Check
duplicate candidates by employer requisition ID before counting. Use stable history keys only within this version. Old company/title IDs will not
match the new IDs. Earlier snapshots and history should be archived separately.

## Verification and duplicate policy

Only an employer source with a matching configured employer_names entry,
same hostname and a requisition can produce an employer record. For a new
source, confirm the official domain and exact hiring name independently before
adding that entry. A board can be corroborated against a separately retrieved
employer record via the application path, title and country. The engine never
requests that application link. Older authoritative dates and closed records
can disqualify a newer board copy. Evidence can be missing or inconsistent.
Other sources remain unconfirmed. Compare the verification, employer_url,
published and deadline fields and check availability before acting.

Deduplication uses country and host-scoped requisition IDs, otherwise canonical
URLs. Tracking parameters and fragments are ignored. Shared Workday job links
and matching normalized description hashes within a company/title/city group
provide additional evidence. Distinct same-host requisitions are retained.
Possible duplicates need manual review. Localized ads, multiple cities, reused
IDs and agencies can still split or combine records incorrectly.

Experience extraction uses numeric ranges, local-language terms, preferences
and junior titles. min_years and range_end describe the matched expression,
not an upper cap on applicants. Multiple thresholds, borderline ranges and
preferred-only evidence are held for review. Check fit is provisional.
Negation, degree alternatives and written-out numbers need human review.
A missing visa or language field never implies eligibility.

## Operational boundaries

Use trusted configuration and a private, disposable workspace only. Keep
reports and .job-private outside version control. The historical archive has
dis/<source ID> index files and detaildata/<unique name> with the exact URL
on line one and page content below. Live runs export results, not raw archives.
The offline tests create a self-contained synthetic fixture, so they also run
in a fresh checkout. Missing detail pages appear as uncached link. There is no
automatic connection or retry to fill offline gaps. Use the same --as-of and
archive for comparisons. The as-of option is rejected with --live.

Content filtering and robots checks are application controls. Treat all
excerpts and external links as untrusted. Do not mount credentials. Proxy DNS,
DNS rebinding, egress filtering, secret isolation, approval prompts and write
protection of Git and agent settings require independent runner controls.
The nested sandbox could not start in Phase 1. The socket-denial replay
only validated this offline execution path. It did not validate the live
transport or establish production isolation. No personal data should be used.

## Release review limits

The default configuration includes fixed search URLs, sitemap names and
individual postings. These can expire. Only sources with configured employer
names can qualify for direct verification. Site coverage, indexed countries
and refresh dates do not certify a complete search. A failed parse may skip
the remaining records on a page. An absent result is not proof of no vacancies.
The 2026-12-29 replay lacked 84 linked pages. No live checks were made in
the final review. The cached evidence cannot establish current availability.

Run one writer per output directory. Reports replace prior files individually,
without locking or a transaction across formats. Keep cache and output paths
private and free of links. Snapshots and exports can contain third-party
contact information. Do not share them without review. Treat application
URLs as unverified, even when HTTPS. The configured host and robots checks
do not establish permission to reuse site content. Review each source before
authorizing a live run. Default project networking remains disabled.
