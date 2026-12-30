"""Private, synthetic evidence summaries over the latest accepted Importer rows."""
from collections import Counter, defaultdict
import re

from apps.transfer.contracts import require
from .ranking import labels, norm

LEVELS = ("basic", "intermediate", "advanced")
DEMAND = ("mandatory", "preferred")
UNRESOLVED = ("unknown", "ambiguous", "contradictory")


def percent(count, sample):
    return round(100 * count / sample, 2) if sample else None


def options(engine, domain, settings):
    require(type(settings) is dict and set(settings) <= {"countries","industries","roles","experience"})
    allowed = dict(countries={norm(c) for c in engine.priority}, industries=labels(domain["industries"]),
                   roles=labels(domain["titles"]), experience={"entry","early","experienced","unknown"})
    selected = {}
    for key, values in settings.items():
        selected[key] = labels(values)
        require(selected[key] <= allowed[key])
    return selected


def candidate(engine, domain, details):
    def canonical(name):
        return engine.alias.get(norm(name), norm(name))
    known = labels(domain["skills"])
    absent = {canonical(s) for s in labels(details.get("missing_skills", []), True)}
    require(absent <= known and not absent & engine.have)
    levels = details.get("proficiency", {})
    require(type(levels) is dict and len(levels) <= 64)
    result = {}
    for key, level in levels.items():
        skill = canonical(key)
        require(skill in known and skill in engine.have and skill not in result and level in LEVELS)
        result[skill] = level
    return absent, result


def explicit_levels(engine, body):
    # Only a complete, single-skill requirement statement qualifies.
    levels = defaultdict(set)
    for clause in re.split(r"[.;!?\n]", norm(body)):
        level, _, rest = clause.strip().partition(" ")
        if level not in LEVELS:
            continue
        token = engine.rules["skills"].match(rest)
        if token and engine.rules["mandatory"].fullmatch(rest[token.end():].strip()):
            levels[engine.alias.get(token[0], token[0])].add(level)
    return levels


def individual(engine, job, row, absent, levels):
    wanted = explicit_levels(engine, job["description"])
    outcome = {}
    for skill, proof in row["skills"].items():
        demand = proof["demand"]
        required = sorted(wanted[skill]) if demand == "mandatory" else []
        actual = levels.get(skill)
        if demand in UNRESOLVED:
            status = "unresolved"
        elif demand not in DEMAND:
            status = "not_scored"
        elif len(required) > 1:
            status = "conflicting_levels"
        elif proof["match"] == "transferable":
            status = "transferable"
        elif skill in absent:
            status = "missing"
        elif skill not in engine.have:
            status = "unknown_skill"
        elif required and actual is None:
            status = "unknown_proficiency"
        elif required and LEVELS.index(actual) < LEVELS.index(required[0]):
            status = "proficiency_gap"
        else:
            status = "matched"
        outcome[skill] = dict(status=status, demand=demand, candidate_level=actual,
                              required_levels=required, via=proof["via"], evidence=proof["excerpts"])
    return outcome


def unique_listings(jobs):
    # Importer already selects the latest revision per source + requisition.
    # Collapse identical repeats. Omit conflicting copies of the same listing.
    listings = {}
    for job in jobs:
        key = job["listing"]
        comparable = {k:v for k,v in job.items() if k not in {"req","retrieved"}}
        if key not in listings:
            listings[key] = (job, comparable)
        else:
            old, previous = listings[key]
            if previous != comparable:
                listings[key] = (None, None)
            elif (job["source"],job["req"]) < (old["source"],old["req"]):
                listings[key] = (job, comparable)

    return listings


def experience_level(years):
    return ("unknown" if len(years) != 1 else "entry" if years[0] == 0 else
            "early" if years[0] <= 3 else "experienced")


def summarize(engine, domain, jobs, settings, details):
    filters = options(engine, domain, settings)
    absent, levels = candidate(engine, domain, details)
    listings = unique_listings(jobs)
    vacancies = []
    counts = defaultdict(Counter)
    support = defaultdict(list)
    covered = 0
    for job, _ in listings.values():
        if job is None:
            continue
        row = engine.score(job)
        if row["exclusions"] or not (row["titles"] or row["keywords"]):
            continue
        years = row["years"]
        level = experience_level(years)
        values = dict(countries={norm(row["country"])}, industries=set(row["industries"]),
                      roles=set(row["titles"]), experience={level})
        if any(not selected & values[k] for k,selected in filters.items()):
            continue
        skills = individual(engine, job, row, absent, levels)
        ref = job["source"] + "/" + job["req"]
        target = bool(row["titles"])
        vacancies.append(dict(ref=ref, country=row["country"], title=row["title"], published=job["published"],
                              retrieved=job["retrieved"], current_verification="unknown",
                              experience=level, target_role=target, industries=row["industries"], skills=skills))
        covered += any(v["demand"] in DEMAND for v in skills.values())
        for skill, item in skills.items():
            demand = item["demand"]
            if demand not in DEMAND:
                continue
            c = counts[skill]
            c[demand] += 1
            if item["status"] in ("missing","transferable","proficiency_gap"):
                support[skill].append(ref)
                c["gap_units"] += 1 if item["status"] == "transferable" else 2
                c["target"] += target
                c["mandatory_gap"] += demand == "mandatory"

    n = len(vacancies)
    market, priorities = [], []
    for skill,c in sorted(counts.items()):
        total = sum(c[k] for k in DEMAND)
        market.append(dict(skill=skill,count=total,percent=percent(total,n),
                           **{k:c[k] for k in DEMAND}, **{k+"_percent":percent(c[k],n) for k in DEMAND}))
        if support[skill]:
            points = dict(demand=30*total, mandatory=30*c["mandatory_gap"],
                          target_role=20*c["target"], candidate_gap=10*c["gap_units"])
            priorities.append(dict(skill=skill,score=round(sum(points.values())/n,4),
                                   points_before_division=points, vacancies=sorted(support[skill])))
    return dict(schema="synthetic.gaps.v1", domain=engine.profile["domain"], filters=settings,
                accepted_rows=len(jobs), duplicate_rows=len(jobs)-len(listings),
                conflicting_listings=sum(j is None for j,_ in listings.values()),
                sample_size=n, with_demand=covered, coverage_percent=percent(covered,n),
                dated=sum(v["published"] is not None for v in vacancies),
                freshness="Historical imports only. Current availability and conflict status unknown.",
                market=market, priorities=sorted(priorities,key=lambda p:(-p["score"],p["skill"])),
                vacancies=sorted(vacancies,key=lambda v:v["ref"]))


def readable(report):
    lines = [f"Historical sample: {report['sample_size']} vacancies, {report['with_demand']} with explicit demand.",
             report["freshness"], "Learning priorities (out of 100)"]
    for p in report["priorities"]:
        lines.append(f"  {p['skill']}: {p['score']} ({len(p['vacancies'])} supporting vacancies)")
    lines.append("Demand (mandatory / preferred)")
    for r in report["market"]:
        lines.append(f"  {r['skill']}: {r['percent']}% ({r['mandatory']} / {r['preferred']})")
    for v in report["vacancies"]:
        lines.append(v["ref"] + "  " + ", ".join(
            f"{k} ({s['demand']}): {s['status']}" for k,s in v["skills"].items()))
    return "\n".join(lines)
