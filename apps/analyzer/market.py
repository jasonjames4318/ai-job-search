"""Descriptive statistics over the historical, accepted synthetic sample."""
from collections import defaultdict
import re
from statistics import median

from apps.transfer.contracts import require
from .gaps import DEMAND, experience_level, percent, unique_listings
from .ranking import Matcher, labels, norm

DIMS = ("country", "region", "industry", "domain", "role", "experience", "employer")
CONDITIONS = ("language", "authorization", "sponsorship", "relocation")
PERIOD = {"annually":"year", "monthly":"month", "hourly":"hour", "weekly":"week",
          "per year":"year", "per month":"month", "per hour":"hour", "per week":"week"}
MONEY = re.compile(r"(eur|gbp|chf|aud|nok|sek|dkk|usd) ([1-9][0-9]{0,5})"
                   r"(?: *[-–] *([1-9][0-9]{0,5}))? (annually|monthly|weekly|hourly|per year|per month|per week)"
                   r"(?: (gross|net))?(?: (base|total))?\.?")
TERMS = {
    "language": r"(?:english|german|italian|french|dutch|swedish|norwegian|danish|finnish)(?: [abc][12])? required|no language requirement",
    "authorization": r"right to work required|work permit required|work authorization required",
    "sponsorship": r"(?:visa )?sponsorship (?:available|provided|not available)|no (?:visa )?sponsorship",
    "relocation": r"relocation (?:required|available|provided|not required)|no relocation",
}


# Whole statements only. Never accept a matched substring as an exact offer.
CUE = re.compile(r"[€£$]|\b(?:eur|gbp|chf|aud|nok|sek|dkk|usd|salary|salaries|pay|wage|compensation|"
                 r"stipendio|retribuzione|gehalt|salaire|ral|bonus|commissions?|allowances?|ote|remuneration)\b"
                 r"|\b\d+\s*(?:annually|monthly|hourly|weekly|per year|per month|per hour|per week)\b")
LABEL = re.compile(r"^(?:salary|pay|wage|compensation|stipendio|retribuzione|gehalt|salaire|ral)\b"
                   r"(?: is)?\s*:?\s*")
BOUNDS = {"upper_bound": r"up to|at most|maximum|max|capped at|no more than|fino a|bis zu|höchstens|jusqu['’]à",
          "lower_bound": r"at least|minimum|min|starting at|starting from|from|no less than|a partire da|"
                         r"mindestens|ab|à partir de"}
CONDITIONAL = re.compile(r"\b(?:or|if|depending|dependent|subject to|based on|conditional|variable|bonus|"
                         r"commissions?|allowances?|ote|performance|oppure|in base a|a seconda|oder|je nach|"
                         r"abhängig|ou|selon|en fonction)\b")
# Only complete, independently identifiable non-pay statements may be skipped.
NON_PAY = re.compile(
    r"variable frequency (?:drives?|motors?)|"
    r"(?:(?:up to|at least|minimum|requires) )?[0-9]+ (?:years?|years? experience|office days)(?: required)?|"
    r"(?:travel (?:up to )?[0-9]+%|(?:up to )?[0-9]+% travel)|"
    r"team of [0-9]+ (?:employees|engineers|people)|net zero by [0-9]{4}|"
    r"remote work depending on location|(?:if available, )?start in [0-9]{4}")


def statement_pay(text):
    text = LABEL.sub("", text.removesuffix(".").strip())
    if CONDITIONAL.search(text):
        return "conditional", None
    kind = None
    for name, words in BOUNDS.items():
        prefix = re.match(r"(?:" + words + r")\b\s*:?\s*", text)
        suffix = re.search(r"\s+(?:" + words + r")$", text)
        if prefix or suffix:
            kind = name
            text = text[prefix.end():] if prefix else text[:suffix.start()]
            break
    # Accept a single comma only as a full thousands group, never as a decimal.
    text = re.sub(r"\b([1-9][0-9]{0,2}),([0-9]{3})\b", r"\1\2", text)
    dimensions = DIMENSIONS.match(text)
    if dimensions and text[dimensions.end():].startswith(" "):
        text = text[dimensions.end():].strip() + " " + dimensions[0]
    match = MONEY.fullmatch(text)
    if not match:
        return "ambiguous", None
    currency, lo, hi, period, tax, basis = match.groups()
    if hi and int(hi) <= int(lo):
        return "contradictory", None
    if hi and kind:
        return "ambiguous", None
    units = (currency.upper(), PERIOD[period], tax or "unspecified", basis or "unspecified")
    return kind or ("range" if hi else "point"), (units, int(lo), int(hi or lo))


# Keep source spans intact. Only join presentation fragments that together
# form a complete supported offer, never arbitrary neighboring paragraphs.
BREAK = re.compile(r"[\r\n\u2028\u2029•◦▪‣]+(?:[ \t]*\*[ \t]+)?")
DIMENSIONS = re.compile(r"(?:(?:gross|net)(?: (?:base|total))?|base|total)")
MAX_FRAGMENTS = 16
MAX_CHARS = 256


def presentation(text):
    return norm(BREAK.sub(" ", text)).removeprefix("* ")


def limits(raw, description):
    # Check the whole retained context before recognizing one amount. Never
    # shorten a window and retry on the unqualified suffix.
    reasons = []
    for field, value in (("structured", raw or ""), ("description", description)):
        if sum(bool(presentation(s)) for s in BREAK.split(value)) > MAX_FRAGMENTS:
            reasons.append(field + "_fragment_limit")
        if len(presentation(value)) > MAX_CHARS:
            reasons.append(field + "_character_limit")
    return reasons


# Only discard complete, independently identifiable non-pay sentences.
# Unknown prose stays in scope, even when it contains no currency or digits.
SENTENCE = re.compile(r"[;!]|\.(?=\s|$)")
CONTEXT_ONLY = re.compile(
    r"requires [0-9]{1,2} years? of experience|no nationality restrictions|"
    r"(?:training|mentoring) provided by (?:the |our )?(?:engineering |technical )?team")
# A closed vocabulary prevents a duty ending in a detached pay condition
# from being discarded just because it starts with a work verb.
DUTY_WORDS = frozenset((
    "design develop test validate verify review document build maintain implement measure "
    "and for of the on during in with a an at our electronic electrical mechanical software "
    "power converters inverter inverters industrial drives switching losses dc/dc prototypes "
    "renewable energy laboratory results semiconductor fixtures thermal margins load cycles "
    "gate driver boards traction isolation bench hardware testing systems engineering "
    "circuits control embedded components products equipment data tools reports technical "
    "documentation production quality processes team support").split())


def pay_context(description):
    retained = []
    for sentence in SENTENCE.split(description):
        line = presentation(sentence)
        if not line or CONTEXT_ONLY.fullmatch(line) or any(
                re.fullmatch(pattern, line) for pattern in TERMS.values()):
            continue
        words = line.split()
        if (len(words) >= 3 and words[0] in ("design","develop","test","build","maintain","verify")
                and DUTY_WORDS.issuperset(words)):
            continue
        retained.append(sentence)
    return retained


def descriptive_claims(sentences, unrelated):
    for sentence in sentences:
        text = presentation(sentence)
        if not text:
            continue
        claim = statement_pay(text)
        if claim[1] is not None:
            yield sentence, claim
            continue
        # Treat every unexplained fragment as evidence, even without a
        # currency marker. No retry on a smaller subset of an offer.
        for part in BREAK.split(sentence):
            fragment = presentation(part)
            if fragment and fragment not in unrelated and not NON_PAY.fullmatch(fragment):
                yield part, statement_pay(fragment)


def salary(job, unrelated=frozenset()):
    raw = job["salary"]
    description = job["description"]
    sentences = pay_context(description) if raw or CUE.search(norm(description)) else []
    reasons = limits(raw, ". ".join(sentences))
    if reasons:
        return dict(classification="ambiguous", structured=raw, description=description,
                    excerpts=[], signals=[], included_in_statistics=False,
                    manual_review=reasons), None
    observations = list(descriptive_claims(sentences, unrelated))
    excerpts = [part for part, _ in observations]
    claims = ([statement_pay(presentation(raw))] if raw else []) + [claim for _, claim in observations]
    kinds = {kind for kind, _ in claims}
    # Explicit, compatible detail may refine an unspecified dimension.
    # Never choose between incompatible dimension labels or amounts.
    values = [value for _, value in claims if value is not None]
    amounts = set()
    if values:
        units = []
        for column in zip(*(v[0] for v in values)):
            explicit = set(column) - {"unspecified"}
            if len(explicit) > 1:
                kinds.add("contradictory")
            units.append(next(iter(explicit)) if len(explicit) == 1 else "unspecified")
        amounts = {(tuple(units), lo, hi) for _, lo, hi in values}
    # A bare field cannot overrule constraints in the surrounding evidence.
    if not claims:
        kind = "missing"
    elif "contradictory" in kinds or len(amounts) > 1 or {"upper_bound","lower_bound"} <= kinds:
        kind = "contradictory"
    elif "conditional" in kinds:
        kind = "conditional"
    elif "ambiguous" in kinds or not raw:
        kind = "ambiguous"
    elif "upper_bound" in kinds or "lower_bound" in kinds:
        kind = "upper_bound" if "upper_bound" in kinds else "lower_bound"
    elif not observations:
        kind = "ambiguous"
    else:
        kind = "range" if "range" in kinds else "point"
    if kind == "ambiguous":
        reasons.append("incomplete_or_unsupported" if observations and raw else "missing_corroboration")
    elif kind in ("conditional","contradictory"):
        reasons.append(kind)
    evidence = dict(classification=kind, structured=raw, description=description,
                    manual_review=reasons, excerpts=excerpts,
                    signals=sorted(kinds), included_in_statistics=kind in ("point", "range"))
    if kind in ("point", "range", "upper_bound", "lower_bound"):
        units, lo, hi = next(iter(amounts))
        evidence.update(currency=units[0], period=units[1], tax=units[2], basis=units[3],
                        minimum=None if kind == "upper_bound" else lo,
                        maximum=None if kind == "lower_bound" else hi)
        if kind in ("point", "range"):
            return evidence, (units + (kind,), lo, hi)
    return evidence, None


def share(rows, n):
    return dict(count=len(rows), denominator=n, percent=percent(len(rows), n),
                refs=[r["ref"] for r in rows])


def pay_summary(rows):
    groups = defaultdict(list)
    for r in rows:
        if r["pay"]:
            groups[r["pay"][0]].append(r)
    result = []
    for key, group in sorted(groups.items()):
        lows = [r["pay"][1] for r in group]
        highs = [r["pay"][2] for r in group]
        currency, period, tax, basis, kind = key
        entry = dict(currency=currency, period=period, tax=tax, basis=basis, kind=kind,
                     minimum=min(lows), maximum=max(highs), small_sample=len(group)<5,
                     **share(group, len(rows)))
        if kind == "range":
            entry.update(median_minimum=median(lows), median_maximum=median(highs))
        else:
            entry["median"] = median(lows)
        result.append(entry)
    categories = defaultdict(list)
    for row in rows:
        categories[row["interpretation"]["classification"]].append(row)
    return dict(classifications={k:share(v,len(rows)) for k,v in sorted(categories.items())},
                usable=share([r for r in rows if r["pay"]],len(rows)),
                missing=share(categories["missing"],len(rows)),
                unresolved=share([r for r in rows if r["interpretation"]["classification"] in ("conditional","ambiguous","contradictory")],len(rows)),
                groups=result)


def statement(job, field):
    value = norm(job[field] or "").removesuffix(".")
    if not re.fullmatch(TERMS[field], value):
        return []
    clauses = re.split(r"[.;!?]", norm(job["description"]))
    other = {s.strip() for s in clauses if re.fullmatch(TERMS[field],s.strip())}
    return [] if other - {value} else [value]


def distribution(rows, field, compare=False):
    groups = defaultdict(list)
    for row in rows:
        for value in row[field]:
            groups[value].append(row)
    result = {}
    for value, group in sorted(groups.items()):
        entry = share(group,len(rows))
        if compare:
            entry.update(compensation=pay_summary(group),
                         conditions={k:distribution(group,k) for k in CONDITIONS})
        result[value] = entry
    return dict(missing_or_unresolved=share([r for r in rows if not r[field]],len(rows)), groups=result)


def summarize(config, geography, jobs, filters):
    require(type(filters) is dict and filters.keys() <= set(DIMS))
    selected = {k:labels(v) for k,v in filters.items()}
    # No private profile is required for public sample statistics.
    engines = {}
    for name in sorted(config["domains"]):
        neutral = dict(domain=name, synthetic=True, skills=[], years=None, languages=[],
                       qualifications=[], authorized=[], denied=[], salary=None)
        engines[name] = Matcher(config, neutral, geography)
    require(engines and selected.get("domain",set()) <= engines.keys())
    unrelated = set()
    for domain in config["domains"].values():
        unrelated.update(map(norm, domain["industries"]))
        unrelated.update(norm(action+" for "+industry) for action in domain["responsibilities"]
                         for industry in domain["industries"])
        for skill in domain["skills"]:
            for qualifier in ("mandatory","preferred","negative"):
                unrelated.update(norm(skill+" "+word) for word in config["terms"][qualifier])
    unrelated.update(map(norm, config["terms"]["growth"]))
    listings = unique_listings(jobs)
    observed = defaultdict(set)
    for job in jobs:
        observed[job["listing"]].add(job["retrieved"][:7])
    rows = []
    for job, _ in listings.values():
        if job is None:
            continue
        location = norm(job["location"])
        regions = re.findall(r"(?:^|[,;] *)region: *([^,;]+)",location)
        months = observed[job["listing"]]
        # Only an explicit city field or the supported "City, region: X"
        # fixture convention identifies a city. Preserve the full source string.
        city = re.fullmatch(r"(?:city: *)?([^,;:]+)(?:[,;] *region: *[^,;:]+)",job["location"].strip(),re.I)
        if not city:
            city = re.fullmatch(r"city: *([^,;:]+)",job["location"].strip(),re.I)
        label = city[1].strip() if city else ""
        if not re.fullmatch(r"[^\W\d_]+(?:[ .’'-]+[^\W\d_]+)*",label):
            label = ""
        interpretation, pay = salary(job, unrelated)
        row = dict(city=label if label and norm(label) not in ("unknown","remote","hybrid","unspecified","not disclosed","multiple locations") else None,
                   location=job["location"], application=job.get("application"), ref=job["source"]+"/"+job["req"], country=[job["country"]],
                   region=regions if len(regions)==1 else [], employer=[norm(job["company"])],
                   published=[job["published"][:7]] if job["published"] else [],
                   collected=sorted(months) if len(months)==1 else [],
                   interpretation=interpretation, pay=pay, listing=job["listing"], retrieved=job["retrieved"], domain=[], industry=set(), role=set())
        demands = defaultdict(set)
        for name, engine in engines.items():
            if name not in selected.get("domain",engines):
                continue
            scored = engine.score(job)
            if scored["exclusions"] or not (scored["titles"] or scored["keywords"]):
                continue
            if any(k in selected and not selected[k].intersection(scored[f])
                   for k,f in (("role","titles"),("industry","industries"))):
                continue
            row["domain"].append(name)
            row["industry"].update(scored["industries"])
            row["role"].update(scored["titles"])
            row["experience"] = [experience_level(scored["years"])]
            for skill, proof in scored["skills"].items():
                demands[skill].add(proof["demand"])
        if not row["domain"] or any(not values.intersection(map(norm,row[k])) for k,values in selected.items()):
            continue
        for field in CONDITIONS:
            row[field] = statement(job,field)
        row["skill"] = sorted(s for s,values in demands.items() if len(values)==1 and values <= set(DEMAND))
        rows.append(row)
    rows.sort(key=lambda r:r["ref"])
    dims = {k:distribution(rows,k,k in ("country","industry")) for k in DIMS}
    skills = distribution(rows,"skill")
    for skill, entry in skills["groups"].items():
        entry["compensation"] = pay_summary([r for r in rows if skill in r["skill"]])
    return dict(schema="synthetic.market.v1", filters=filters, accepted=len(jobs),
                duplicate_rows=len(jobs)-len(listings), conflicting_listings=sum(j is None for j,_ in listings.values()),
                evidence={r["ref"]:{"listing":r["listing"],"application":r["application"],
                         "location":r["location"],"city":r["city"],"region":next(iter(r["region"]),None),"retrieved":r["retrieved"],"salary":r["interpretation"]["structured"],"compensation":r["interpretation"],"current_verification":"unknown"} for r in rows},
                sample_size=len(rows), dimensions=dims, compensation=pay_summary(rows), skills=skills,
                publication_month=distribution(rows,"published"), collection_month=distribution(rows,"collected"),
                limitations=["Historical imported sample only. Current verification and availability unknown.",
                             "Conservative compensation exclusions may disproportionately favor shorter or simpler "
                             "vacancy descriptions. The usable compensation sample may not represent the selected vacancies.",
                             "Observed months only. Gaps do not mean zero demand. Groups may overlap.",
                             "Skill and pay co-occurrence does not establish a causal effect."])


def readable(report):
    lines = [f"Historical sample: {report['sample_size']} unique vacancies", *report["limitations"]]
    for name, dim in list(report["dimensions"].items()) + [(k,report[k]) for k in
                                                          ("publication_month","collection_month","skills")]:
        lines.append(f"{name} (unknown: {dim['missing_or_unresolved']['count']})")
        for value, entry in dim["groups"].items():
            lines.append(f"  {ascii(value)}: {entry['count']} / {entry['denominator']} ({entry['percent']}%)")
            if "compensation" in entry:
                lines.append(f"    usable pay: {entry['compensation']['usable']['count']} / {entry['count']}")
            for field, info in entry.get("conditions",{}).items():
                for claim, count in info["groups"].items():
                    lines.append(f"    {field} {ascii(claim)}: {count['count']} / {entry['count']}")
    pay = report["compensation"]
    lines.append(f"Usable advertised pay: {pay['usable']['count']} / {report['sample_size']}")
    for kind, item in pay["classifications"].items():
        lines.append(f"  {kind}: {item['count']} / {item['denominator']}")
    for g in pay["groups"]:
        center = g.get("median") if g["kind"]=="point" else (g["median_minimum"],g["median_maximum"])
        lines.append(f"  {g['currency']}/{g['period']} {g['tax']} {g['basis']} {g['kind']} "
                     f"n={g['count']} min={g['minimum']} median={center} max={g['maximum']}"
                     + (" (small sample)" if g["small_sample"] else ""))
    return "\n".join(lines)
