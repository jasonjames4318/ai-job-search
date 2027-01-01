"""Read only a deployment-pinned snapshot of the synthetic Importer's closed DB."""
from contextlib import closing
from hashlib import sha256
import os
import sqlite3

from apps.runtime import ROOT, checked, read_config, storage
from apps.transfer.contracts import MODE, REPORT, LABEL, FEED, LIMIT, encode, records, require
from .quarantine import reasons
from .ranking import Matcher

MAX_DB = 64 * 1024**2


def imported(path, pin):
    require(pin is not None)
    with checked(path).open("rb") as stream:
        raw = stream.read(MAX_DB+1)
    require(0 < len(raw) <= MAX_DB and sha256(raw).hexdigest() == pin)
    latest = {}
    with closing(sqlite3.connect(":memory:")) as db:
        db.deserialize(raw)
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA temp_store=MEMORY")
        require(dict(db.execute("SELECT name,type FROM sqlite_master WHERE type!='index'"))
                == {"jobs":"table","batches":"table"})
        total = previous = 0
        for batch, feed, sequence, digest in db.execute("SELECT batch,feed,seq,digest FROM batches ORDER BY seq"):
            require(feed == FEED and type(sequence) is int and sequence > previous)
            previous = sequence
            items = db.execute("SELECT source,req,body,quarantine FROM jobs WHERE batch=? ORDER BY rowid LIMIT 1001",
                               (batch,)).fetchall()
            require(0 < len(items) <= 1000 and sum(len(r[2]) for r in items) <= LIMIT)
            payload = b'{"records":[' + b','.join(r[2] for r in items) + b']}'
            require(sha256(payload).hexdigest() == digest)
            for (source, req, _, held), job in zip(items, records(payload), strict=True):
                require((source,req) == (job["source"],job["req"]) and type(held) is str)
                # A quarantined revision also suppresses the previous accepted one.
                latest[source,req] = None if held or reasons(job) else job
            total += len(items)
        require(0 < total == db.execute("SELECT count(*) FROM jobs").fetchone()[0] <= 10000)
    return [row for row in latest.values() if row is not None]


def intelligence(config, geography, jobs, profile, filters):
    """Compose the three engines over the same already validated historical rows."""
    from .market import summarize as market_summary
    from .gaps import summarize as gap_summary
    require(type(profile) is dict)
    engine = Matcher(config, ranking_fields(profile), geography)
    domain = profile["domain"]
    personal = gap_summary(engine, config["domains"][domain], jobs, filters, profile)
    names = {"countries":"country", "roles":"role", "industries":"industry", "experience":"experience"}
    selection = {names[k]:v for k,v in filters.items()}
    sample = market_summary(config, geography, jobs, dict(selection, domain=[domain]))
    evidence = sample["evidence"]
    require(len(evidence) == sample["sample_size"] == personal["sample_size"]
            and set(evidence) == {v["ref"] for v in personal["vacancies"]})
    selected = []
    for job in jobs:
        ref = job["source"] + "/" + job["req"]
        if ref in evidence:
            require(evidence[ref]["listing"] == job["listing"])
            # R3.1 compares simple annual amounts. Do not feed it a bare
            # structured amount if R3.3 could not confirm a comparable point.
            pay = evidence[ref]["compensation"]
            comparable = (pay["classification"] == "point" and pay["period"] == "year"
                          and pay["tax"] == pay["basis"] == "unspecified")
            selected.append(job if comparable else dict(job, salary=None))
    ranking = engine.rank(selected)
    require(len(ranking) == len(evidence))
    for row in ranking:
        row["ref"] = row["source"] + "/" + row["req"]
        pay = evidence[row["ref"]]["compensation"]
        if row["salary"] is None and pay["classification"] != "missing":
            row["uncertainty"].append("pay excluded from comparison: " + pay["classification"])
    if MODE != "demo":
        by_ref = {r["ref"]:r for r in ranking}
        for job in selected:
            ref = job["source"]+"/"+job["req"]
            entry, row = evidence[ref], by_ref[ref]
            entry.update(input_sha256=job["input_sha256"], published=job["published"])
            missing = [k for k in ("application","published","deadline","language","authorization",
                                   "sponsorship","nationality") if not job[k]]
            if len(row["years"]) != 1:
                missing.append("experience threshold")
            # Ranking sees comparable pay only. Check disclosure against the market evidence.
            if entry["compensation"]["classification"] == "missing":
                missing.append("salary")
            if missing:
                row["uncertainty"].append("Manual review: missing or uncertain " + ", ".join(missing))
                if row["eligibility"]["status"] == "confirmed":
                    row["eligibility"]["status"] = "unknown"
            row.update(application_readiness="unverified" if job["application"] else "unavailable",
                       freshness="dated observation" if job["published"] else "unknown",
                       review_only=bool(missing) or row["eligibility"]["status"] == "unknown")
        for section in (personal,sample):
            section["schema"] = section["schema"].replace("synthetic",REPORT,1)
    return dict(schema=REPORT+".intelligence.v1", domain=domain, weights=engine.weights,
                sample_size=len(ranking), rankings=ranking, gaps=personal, market=sample)


def overview(report):
    from .market import readable as market_text
    from .gaps import readable as gap_text
    lines = ["Personal suitability: " + ascii(report["domain"]), "Component weights: " + ascii(report["weights"])]
    for row in report["rankings"][:5]:
        lines.append(f"{ascii(row['ref'])} {ascii(row['title'])} score={row['score']} "
                     f"coverage={row['coverage']}% eligibility={row['eligibility']['status']} "
                     f"components={ascii(row['components'])} unknown={ascii(row['unknown'])} "
                     f"uncertainty={ascii(row['uncertainty'])}")
    lines.append(gap_text(dict(report["gaps"], vacancies=report["gaps"]["vacancies"][:5])))
    lines.append("First five gaps by reference and top five rankings shown. Full details in intelligence.json.")
    lines.append(market_text(report["market"]))
    return "\n".join(lines)


def ranking_fields(profile):
    require(type(profile) is dict)
    return {k:v for k,v in profile.items() if k not in ("missing_skills","proficiency")}


def report_path(base, suffix, versions):
    revision = "-" + versions[suffix] if versions else ""
    return checked(base/f"intelligence{suffix}{revision}.json")


def main(*, gaps=False, market=False, integrated=False, dashboard=False, quiet=False):
    try:
        require(MODE == "demo" or (integrated and quiet))
        base = storage("analyzer", "analyzer")
        require(base.is_dir() and base.stat().st_mode & 0o077 == 0)
        config = read_config(ROOT/"config/domains.json")
        jobs = imported(base/"imported.sqlite", config["snapshot_sha256"])
        if integrated:
            from .dashboard import configuration
            geography = read_config(ROOT/"config/search/international.json")
            suffix, opts, versions, profile = configuration(base, config, geography)
            if profile is None:
                profile = read_config(base/f"profile{suffix}.json")
            require(not opts or (type(profile) is dict and opts["domain"] == profile["domain"]))
            filters = checked(base/f"gap_filters{suffix}.json")
            report = intelligence(config, geography, jobs, profile, read_config(filters) if filters.exists() else {})
            report["snapshot_sha256"] = config["snapshot_sha256"]
            if MODE != "demo":
                report.update(feed=FEED, data_label=LABEL, synthetic_candidate=True, production=False)
            data = encode(report)
            target = report_path(base,suffix,versions)
            if dashboard:
                from .dashboard import publish
                name = publish(target, report, data, opts)
                if not quiet:
                    print("Synthetic dashboard saved offline",name)
                return name
        elif market:
            from .market import readable, summarize
            filters = checked(base/"market_filters.json")
            report = summarize(config, read_config(ROOT/"config/search/international.json"), jobs,
                               read_config(filters) if filters.exists() else {})
            data = encode(report)
            target = checked(base/"market.json")
        else:
            profile = read_config(base/"profile.json")
            ranking_profile = profile
            if gaps:
                ranking_profile = ranking_fields(profile)
            matcher = Matcher(config, ranking_profile, read_config(ROOT/"config/search/international.json"))
            if gaps:
                from .gaps import readable, summarize
                filters = checked(base/"gap_filters.json")
                report = summarize(matcher, config["domains"][profile["domain"]], jobs,
                                   read_config(filters) if filters.exists() else {}, profile)
                data = encode(report)
                target = checked(base/"gaps.json")
            else:
                data = encode(dict(schema="synthetic.ranking.v1", domain=profile["domain"], weights=matcher.weights,
                                   results=matcher.rank(jobs)))
                target = checked(base/"ranking.json")
        with os.fdopen(os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as stream:
            stream.write(data)
        if not quiet:
            print(overview(report) if integrated else readable(report) if gaps or market else "Synthetic ranking saved offline")
    except (ValueError, KeyError, TypeError, AttributeError, OSError, RecursionError, sqlite3.Error):
        raise SystemExit("Unsafe or invalid ranking inputs or output slot") from None
