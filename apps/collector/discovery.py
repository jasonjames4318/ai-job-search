"""Bounded public replay with immutable dated results and incremental history."""
import argparse
from collections import Counter
from datetime import date, datetime
from hashlib import sha256
from pathlib import Path
import tempfile
from urllib.parse import urlsplit

from apps.runtime import ROOT, checked, read_config, storage
from apps.transfer.contracts import (HOSTS, LIMIT, MODE, OPTIONAL, approved_employer,
                                     encode, require, utc, validate, validate_fields)
from tools.discovery.filtering import day, evaluate
from tools.discovery.verification import canonical, employer
from .adapters import SOURCES, adapt, decode, enrich, link
from .export import batch, project

DEMO = {"kind": "employer", "url": "https://careers.example.invalid", "employer_names": ["Synthetic Workshop"]}


def digest(obj):
    return sha256(encode(obj)).hexdigest()


def settings(options):
    cfg = read_config(ROOT/"config/search/international.json")
    groups = {c: g for g in cfg["groups"] for c in g["countries"]}
    require(isinstance(options, dict) and set(options) <= {
        "countries", "priorities", "titles", "keywords", "sectors", "days", "max_years", "employers", "sources"})
    for key in ("countries", "titles", "keywords", "sectors", "employers", "sources"):
        if key in options:
            values = options[key]
            require(type(values) is list and 0 < len(values) <= 64
                    and all(type(v) is str and v.strip() and v.isprintable() and len(v) <= 128 for v in values))
    priorities = options.get("priorities", {})
    require(isinstance(priorities, dict) and priorities.keys() <= groups.keys())
    for c, value in priorities.items():
        require(type(value) is int and 1 <= value <= 4)
        groups[c] = dict(groups[c], priority=value)
    selected = options.get("countries", list(groups))
    require(set(selected) <= groups.keys() and set(options.get("sources", [])) <= set(SOURCES)
            and set(options.get("sectors", [])) <= cfg["sectors"].keys())
    for key, low in (("days", 1), ("max_years", 0)):
        value = options.get(key, cfg[key])
        require(type(value) is int and low <= value <= cfg[key])
        cfg[key] = value
    cfg["skills"] = options.get("keywords", cfg["skills"])
    return cfg, {c: groups[c] for c in selected}


def read_bytes(path, limit=LIMIT):
    with checked(path).open("rb") as stream:
        raw = stream.read(limit+1)
    require(len(raw) <= limit)
    return raw


def select(job, kind, cfg, countries, today, options):
    if kind not in options.get("sources", SOURCES) or job["country"] not in countries:
        return "outside scope"
    if "employers" in options and job["company"].casefold() not in {e.casefold() for e in options["employers"]}:
        return "employer filter"
    if "titles" in options and not any(t.casefold() in job["title"].casefold() for t in options["titles"]):
        return "title filter"
    for field in ("posted", "expires"):
        value = job.get(field)
        if value is not None:
            if not day(value):
                return "invalid date"
            if value[10:11] == "T":
                try:
                    datetime.fromisoformat(value)
                except ValueError:
                    return "invalid date"
    row = evaluate(job, cfg, countries, today)
    if isinstance(row, str):
        return row
    if "keywords" in options and not row["skills"]:
        return "keyword filter"
    if "sectors" in options and not set(row["sectors"]).intersection(options["sectors"]):
        return "sector filter"
    enrich(job, row)
    return row


# Assigned ISO 3166-1 alpha-2 codes for intake only. Never a transfer policy.
INTAKE_CODES = frozenset("""
AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ
BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM
DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS
GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN
KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ
MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM
PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV
SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI
VN VU WF WS YE YT ZA ZM ZW
""".split())


def acceptance(raw, today, *, normalizations=None):
    """Single manual sample. Bind each decision to its exact UTF-8 input line."""
    require(MODE in ("fixture","public") and 0 < len(raw) <= LIMIT)
    cfg, countries = settings(dict(countries=["IT","CH","DE","NL","AT"]))
    lines = raw.splitlines()
    require(1 <= len(lines) <= 1000)
    outcomes, group, listings = [], {}, {}
    for number, line in enumerate(lines,1):
        try:
            require(0 < len(line) <= 32768)
            entry = decode(line)
            require(type(entry) is dict and entry.get("mode") == MODE)
            del entry["mode"]
            require(set(entry) == {"source","req","company","title","country","location",
                                    "listing","application","retrieved","published","deadline",
                                    "description","salary"})
            proof = sha256(line).hexdigest()
            item = dict.fromkeys(OPTIONAL) | entry | dict(input_sha256=proof)
            if MODE == "public":
                original = entry["description"]
                require(type(original) is str and len(original.encode()) <= 16384)
                if "\u00ad" in original:
                    require(type(normalizations) is list)
                    positions = [i for i,c in enumerate(original,1) if c == "\u00ad"]
                    item["description"] = original.replace("\u00ad","")
                    normalizations.append(dict(
                        line=number, input_sha256=proof, removed="U+00AD",
                        count=len(positions), positions_1_based=positions,
                        original_description_sha256=sha256(original.encode()).hexdigest(),
                        normalized_description_sha256=sha256(item["description"].encode()).hexdigest()))
                validate_fields(item)
                require(item["country"] in INTAKE_CODES)
            else:
                validate(item)
            require(approved_employer(item))
            require(all(len(item[k].encode()) <= 512 for k in ("title","company","location")))
            require(utc(item["retrieved"]).date() <= today)
            if item["salary"]:
                require(item["salary"] in entry["description"] and item["salary"] in item["description"])
        except (ValueError,TypeError,KeyError,OverflowError):
            raise ValueError(f"line {number}: invalid schema, host, employer, country, date or evidence") from None
        key = item["source"],item["req"]
        listings.setdefault(item["listing"],set()).add(key)
        group.setdefault(key,[]).append((number-1,item))
        outcomes.append([number,proof,"review","unresolved"])
    rows = []
    for key, items in group.items():
        # Keep all evidence in conflict checks, including excluded observations.
        if MODE == "public":
            for index, observation in items:
                if observation["country"] not in countries:
                    outcomes[index][2:] = ["excluded","outside geographic scope"]
            if all(outcomes[index][2] == "excluded" for index,_ in items):
                continue
        # No winner for conflicting versions, even if an observation screens out.
        versions = {encode({k:v for k,v in j.items() if k not in ("retrieved","input_sha256")})
                    for _,j in items}
        if len(versions)>1 or any(len(listings[j["listing"]])>1 for _,j in items):
            for i,_ in items:
                if outcomes[i][2] == "review":
                    outcomes[i][3] = "conflicting identity or evidence"
            continue
        i,item = max(items,key=lambda pair: pair[1]["retrieved"])
        for n,_ in items:
            if n != i:
                outcomes[n][2:] = ["duplicate",f"same as line {i+1}"]
        job = dict(item,url=item["listing"],apply=item["application"],posted=item["published"],
                   expires=item["deadline"])
        if item["published"] and item["published"] > item["retrieved"][:10]:
            outcomes[i][3] = "publication after collection"
            continue
        row = select(job,"employer",cfg,countries,today,{})
        if isinstance(row,str):
            status = "review" if "integrity" in row or "invalid" in row else "excluded"
            outcomes[i][2:] = [status,row]
        elif row["application"] != item["application"]:
            outcomes[i][3] = "unsupported destination"
        elif row["status"] not in {"check fit", "undated", "experience unclear", "preferred only",
                                   "conditional", "negated", "multiple thresholds", "borderline"}:
            outcomes[i][3] = row["status"]
        else:
            record = project(row,source=item["source"],retrieved=item["retrieved"],
                             description=item["description"])
            # Keep raw evidence in description. Only pass a supported in-range
            # threshold as structured experience, never an incidental year count.
            if (row["min_years"] is None or row["range_end"] > cfg["max_years"]
                    or row["experience_kind"] == "maximum"):
                record["experience"] = None
            record.update(input_sha256=item["input_sha256"],salary=item["salary"])
            validate(record)
            rows.append(record)
            outcomes[i][3] = "pending import"
    return batch(rows) if rows else b"", outcomes


def replay(raw, options, today, previous):
    require(MODE == "demo")
    cfg, countries = settings(options)
    require(raw.count(b"\n") <= 1000 and b"\r" not in raw.replace(b"\r\n", b"\n"))
    lines = raw.splitlines()
    require(0 < len(lines) <= 1000)
    candidates, events, counts = {}, [], Counter()
    destinations = {key: set(entry["destinations"]) for key, entry in previous.items()}
    for line in lines:
        require(0 < len(line) <= 32768)
        page = decode(line.decode("utf8"))
        kind = page["adapter"]
        job = adapt(page)
        counts[kind] += 1
        proof = dict(adapter=kind, url=job["url"], application=job.get("apply"), sha256=sha256(line).hexdigest())
        key = digest([job["company"].casefold(), job["country"], urlsplit(job["url"]).hostname,
                      job.get("req") or canonical(job["url"])])
        # Retain exact destination evidence even if this observation is screened out.
        if proof["application"]:
            destinations.setdefault(key, set()).add(proof["application"])
        row = select(job, kind, cfg, countries, today, options)
        if isinstance(row, str):
            events.append(dict(id=key, source=proof, event="expired" if row == "closed" else "excluded", reason=row))
            continue
        direct = kind == "employer" and employer(job, DEMO)
        row.update(id=key, source=kind, direct=direct,
                   verification="synthetic employer evidence" if direct and row["published"] else "unverified")
        candidates.setdefault(key, []).append((row, proof))

    state = {key: dict(previous.get(key, {}), destinations=sorted(urls))
             for key, urls in destinations.items()}
    jobs, transfer = [], []
    closed = {e["id"] for e in events if e["event"] == "expired"}
    for key, group in sorted(candidates.items()):
        group.sort(key=lambda pair: (not pair[0]["direct"], canonical(pair[0]["listing"]), pair[1]["sha256"]))
        row = group[0][0]
        variants = {digest({k: v for k, v in r.items() if k not in ("listing", "application")}) for r, _ in group}
        urls = sorted(destinations.get(key, ()))
        current = {p["application"] for _, p in group if p["application"]}
        row["application_conflict"] = len(urls) > 1
        row["destinations"] = urls
        row["application"] = urls[0] if len(urls) == 1 and current else None
        if key in closed or len(variants) > 1 or not row["application"]:
            row["verification"] = "unverified"
        row.pop("fingerprint")
        version = digest({k: v for k, v in row.items() if k != "priority"})
        row["provenance"] = [p for _, p in group]
        for _, proof in group[1:]:
            events.append(dict(id=key, source=proof, event="duplicate"))
        last = previous.get(key)
        if last and "version" not in last:
            last = None  # Only excluded observations so far.
        change = "new" if not last else "unchanged" if last["version"] == version else "updated"
        row.update(change=change, first_seen=last["first_seen"] if last else str(today), last_seen=str(today))
        state[key] = dict(destinations=urls, first_seen=row["first_seen"], last_seen=str(today), version=version, deadline=row["deadline"])
        jobs.append(row)
    for key, old in sorted(state.items()):
        if key in candidates or "version" not in old or old["version"] == "expired":
            continue
        if key in closed or (old["deadline"] and date.fromisoformat(old["deadline"]) < today):
            if key not in closed:
                events.append(dict(id=key, event="expired", reason="previous deadline"))
            old = dict(old, version="expired")
            state[key] = old

    jobs.sort(key=lambda r: (r["priority"], not r["lombardy"], r["country"], r["id"]))
    ids = Counter(r["req"] for r in jobs if r["direct"])
    for row in jobs:
        if (row["verification"] == "unverified" or ids[row["req"]] != 1
                or row["status"] != "check fit" or row["change"] == "unchanged"):
            continue
        if row["application"] and urlsplit(row["application"]).netloc != HOSTS["Demo"]:
            continue  # Keep off-host application evidence local under the existing contract.
        data = project(row, source="Demo", retrieved=today.isoformat()+"T00:00:00Z",
                       description=row["description"])
        if isinstance(data["salary"], dict):
            data["salary"] = encode(data["salary"]).decode()
        transfer.append(data)
    summary = dict(schema="offline.discovery.v1", as_of=str(today), synthetic=True, inputs=len(lines),
                   sources=dict(counts), jobs=len(jobs), events=dict(Counter(e["event"] for e in events)),
                   changes=dict(Counter(r["change"] for r in jobs)), transfer=len(transfer),
                   unverified=sum(r["verification"] == "unverified" for r in jobs))
    files = {"jobs.json": encode(jobs), "events.json": encode(sorted(events, key=encode)),
             "state.json": encode(state), "summary.json": encode(summary)}
    if transfer:
        files["records.json"] = batch(transfer)
    require(all(len(value) <= LIMIT for value in files.values()))
    return files


def receipt(stamp, files):
    hashes = {name: sha256(value).hexdigest() for name, value in files.items()}
    return encode([stamp, hashes]) + b"\n"


def validate_snapshot(files, evidence, stamp):
    """Check cumulative URL sets against independent observations, including exclusions."""
    jobs = decode(files["jobs.json"])
    events = decode(files["events.json"])
    state = decode(files["state.json"])
    require(type(jobs) is list and type(events) is list and type(state) is dict)

    def observe(key, proof):
        url = proof["application"]
        if url is not None:
            evidence.setdefault(key, set()).add(link(url))

    for event in events:
        if "source" in event:
            observe(event["id"], event["source"])
    for row in jobs:
        key = row["id"]
        evidence.setdefault(key, set())
        require(row["provenance"])
        for proof in row["provenance"]:
            observe(key, proof)
    require(state.keys() == evidence.keys())
    for key, urls in evidence.items():
        require(len(key) == 64 and set(key) <= set("0123456789abcdef"))
        entry = state[key]
        require(type(entry) is dict and entry.get("destinations") == sorted(urls))
        if set(entry) == {"destinations"}:
            require(urls)
            continue
        require(set(entry) == {"version", "first_seen", "last_seen", "deadline", "destinations"})
        require(date.fromisoformat(entry["first_seen"]) <= date.fromisoformat(entry["last_seen"]) <= stamp)
        require(entry["version"] == "expired" or len(entry["version"]) == 64)
    for row in jobs:
        require(state[row["id"]].get("last_seen") == str(stamp))
        urls = evidence[row["id"]]
        conflict = len(urls) > 1
        require(row["destinations"] == sorted(urls) and row["application_conflict"] is conflict)
        current = any(p["application"] for p in row["provenance"])
        expected = next(iter(urls)) if len(urls) == 1 and current else None
        require(row["application"] == expected)
        if expected is None:
            require(row["verification"] == "unverified")
    return state


def discover(base, today):
    checked(base)
    preferences = checked(base/"preferences.json")
    options = read_config(preferences) if preferences.exists() else {}
    runs = checked(base/"runs")
    target = runs/today.isoformat()
    ledger = checked(base/"history.jsonl")
    history = read_bytes(ledger) if ledger.exists() else b""
    require(not ledger.exists() or history)
    paths = sorted(runs.iterdir()) if runs.exists() else []
    receipts = history.splitlines(keepends=True)
    require(len(paths) == len(receipts))
    evidence, prior = {}, {}
    required = {"jobs.json", "state.json", "events.json", "summary.json"}
    for path, saved in zip(paths, receipts):
        require(checked(path).is_dir() and date.fromisoformat(path.name).isoformat() == path.name)
        require(path.name <= target.name)
        names = {p.name for p in path.iterdir()}
        require(required <= names <= required | {"records.json"})
        snapshot = {name: read_bytes(path/name) for name in names}
        require(saved == receipt(path.name, snapshot))
        state = validate_snapshot(snapshot, evidence, date.fromisoformat(path.name))
        if path != target:
            prior = state
    files = replay(read_bytes(base/"pages.jsonl"), options, today, prior)
    if target.exists():
        require({p.name for p in target.iterdir()} == set(files)
                and all(read_bytes(target/k) == v for k, v in files.items()))
    else:
        validate_snapshot(files, evidence, today)
        updated = history + receipt(target.name, files)
        require(len(updated) <= LIMIT)
        runs.mkdir(mode=0o700, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=base) as tmp:
            staged = Path(tmp)/"snapshot"
            staged.mkdir(mode=0o700)
            for name, value in files.items():
                (staged/name).write_bytes(value)
            # Publish the receipt first. An interruption leaves a detectable mismatch.
            pending = Path(tmp)/"history"
            pending.write_bytes(updated)
            pending.chmod(0o600)
            pending.replace(ledger)
            staged.rename(target)
    return files["summary.json"]


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--offline", action="store_true", required=True)
    parser.add_argument("--discover", action="store_true", required=True)
    parser.add_argument("--as-of", type=date.fromisoformat, required=True)
    args = parser.parse_args()
    try:
        print(discover(storage("collector", "collector"), args.as_of).decode())
    except (ValueError, KeyError, TypeError, OSError, AttributeError, RecursionError, OverflowError):
        parser.error("invalid synthetic replay, history conflict or unsafe storage")
