"""Static presentation only. The Analyzer supplies a freshly verified reference."""
from base64 import b64encode
from collections import Counter
from datetime import date
from hashlib import sha256
from html import escape
import os
import stat
import re
from pathlib import Path

from apps.runtime import ROOT, checked, read_config
from apps.transfer.contracts import LABEL, REPORT
from .ranking import labels, norm
from .market import TERMS
from apps.transfer.contracts import encode, require

CSS = """
:root{color-scheme:light dark;--bg:#f4f6fa;--card:white;--ink:#17263d;--sub:#52647a;
--line:#dce3eb;--accent:#006e69;--wash:#e0f3ef;--warn:#885005;--sand:#fff4db}
@media(prefers-color-scheme:dark){:root{--bg:#101926;--card:#182536;--ink:#ecf2fa;
--sub:#b1c2d6;--line:#324156;--accent:#74e0cf;--wash:#123e40;--warn:#ffdc99;--sand:#40311f}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 system-ui,sans-serif;
font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
aside{position:fixed;inset:0 auto 0 0;width:225px;padding:34px 18px;background:#11243e;color:#fff;overflow:auto}
.brand{font-size:20px;font-weight:700;margin:0 10px 38px}.brand b{color:#61daca;margin-right:8px}
nav a{display:block;color:#dbe6f5;padding:11px 10px;text-decoration:none;border-radius:7px}
nav a:hover,nav a:focus{background:#254160}nav span{font-size:12px;color:#75daca;margin-right:13px}
main{margin-left:225px;padding:28px 4vw 70px;max-width:1510px}section{padding-top:22px;margin-bottom:12px}
header,.row{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
header{border-bottom:1px solid var(--line);padding-bottom:18px}h1,h2,h3,p{margin:0 0 10px}
h1,h2{letter-spacing:-.035em;line-height:1.2}h1{font-size:34px}h2{font-size:24px;margin-bottom:15px}
h3{font-size:16px}p,small,th{color:var(--sub)}small{font-size:13px}
.tag,mark{font-size:12px;font-weight:700;padding:5px 10px;border-radius:6px;color:var(--accent);background:var(--wash)}
mark,.note{background:var(--sand);color:var(--warn)}.note{padding:14px;border-radius:8px;margin:12px 0}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,285px),1fr));gap:14px}
.stats{grid-template-columns:repeat(4,1fr)}article,details,.panel{background:var(--card);border:1px solid var(--line);
border-radius:12px;padding:18px;min-width:0;margin-bottom:14px}.grid article{margin:0}
strong{font-size:28px;display:block;letter-spacing:-.03em}.stats{margin:20px 0 14px}
meter{width:100%;height:17px;accent-color:var(--accent)}meter::-webkit-meter-optimum-value{background:var(--accent)}
summary{cursor:pointer}summary b{color:var(--accent)}details[open] summary{margin-bottom:14px}
details p:last-child{margin:0}.panel{overflow:auto}table{border-collapse:collapse;width:100%;text-align:left}
th,td{font-size:14px;padding:10px 12px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-weight:600;background:var(--bg)}td:first-child{min-width:100px;font-weight:600}
code{font-size:13px}.row{margin-top:8px}.space{margin-top:16px}
@media(max-width:1050px){.stats{grid-template-columns:repeat(2,1fr)}}
@media(max-width:800px){aside{position:static;width:auto;padding:16px}.brand{margin:0 8px 8px}
nav{display:flex;flex-wrap:wrap}nav a{padding:6px;font-size:13px}nav span{display:none}main{margin:0;padding:18px}
h1{font-size:28px}.stats article{padding:12px}strong{font-size:22px}}
"""
SECTIONS = ("Overview", "Opportunities", "Skill development", "Market intelligence",
            "Compensation", "Profile", "Security & data")


def text(value):
    return escape(str(value)) if value is not None else "Unknown"


def names(values):
    return ", ".join(map(text, values)) or "None listed"


def table(headers, rows):
    head = "".join(f"<th>{text(label)}</th>" for label in headers)
    body = "".join("<tr>"+"".join(f"<td>{text(v)}</td>" for v in row)+"</tr>" for row in rows)
    if not body:
        return "<p>No observations in this sample.</p>"
    return f'<div class="panel"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def bars(title, pairs, n):
    body = [f"<article><h3>{text(title)}</h3>"]
    for label, count in pairs:
        body.append(f'<div class="row">{text(label)}<b>{text(count)} / {text(n)}</b></div>')
        if n:
            body.append(f'<meter aria-label="{text(label)}" max="{text(n)}" value="{text(count)}"></meter>')
    if not n:
        body.append("<p>No vacancies selected.</p>")
    return "".join(body)+"</article>"


def settings(base, config, geography):
    suffix, opts, _, _ = configuration(base, config, geography)
    return suffix, opts


def configuration(base, config, geography):
    """Read one commit record. Never fall back to legacy files after panel adoption."""
    require(not checked(base/".panel-pending").exists())
    path = checked(base/"dashboard.json")
    doc = read_config(path) if path.exists() else None
    if isinstance(doc, dict) and "versions" in doc:
        info = path.stat()
        require(info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o600)
        require(set(doc) == {"versions","options","checksum"})
        versions, opts = doc["versions"], doc["options"]
        require(type(versions) is dict and 1 <= len(versions) <= 99)
        for key, digest in versions.items():
            require(re.fullmatch(r"-(?:0[1-9]|[1-9][0-9])", key)
                    and type(digest) is str and re.fullmatch("[0-9a-f]{64}", digest))
        require(doc["checksum"] == sha256(encode([versions,opts])).hexdigest())
        suffix, opts = validate_settings(opts, config, geography)
        require(suffix in versions)
        profile = versioned_profile(base, suffix, versions[suffix])
        require(profile["domain"] == opts["domain"])
        return suffix, opts, versions, profile
    require(not any(item.name.startswith("panel-profile-") for item in base.iterdir()))
    if not path.exists():
        return "", {}, {}, None
    suffix, opts = validate_settings(doc, config, geography)
    return suffix, opts, {}, None


def versioned_profile(base, suffix, digest):
    path = checked(base/f"panel-profile{suffix}-{digest}.json")
    info = path.stat()
    require(info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o600)
    profile = read_config(path)
    require(type(profile) is dict and sha256(encode([suffix,profile])).hexdigest() == digest)
    return profile


def validate_settings(opts, config, geography):
    require(type(opts) is dict and {"profile","domain"} <= opts.keys()
            <= {"profile","domain","filters","sort","direction"})
    slot = opts["profile"]
    domain = opts["domain"]
    require(type(slot) is int and 1 <= slot <= 99 and type(domain) is str and domain in config["domains"])
    filters = opts.get("filters", {})
    require(type(filters) is dict and filters.keys() <= {
        "country","industry","role","experience","region","city","prefer","authorization","sponsorship",
        "work_authorization","compensation","min_score","min_coverage","as_of","max_days","publication"})
    for key in ("min_score","min_coverage","max_days"):
        if key in filters:
            require(type(filters[key]) is int and 0 <= filters[key] <= (36500 if key=="max_days" else 100))
    require(("max_days" in filters) == ("as_of" in filters))
    if "as_of" in filters:
        day = filters["as_of"]
        require(type(day) is str and date.fromisoformat(day).isoformat() == day)
    spec = config["domains"][domain]
    allowed = {
        "industry":labels(spec["industries"]), "role":labels(spec["titles"]),
        "experience":{"entry","early","experienced"}, "country":{norm(c) for group in geography["groups"] for c in group["countries"]},
        "publication":{"dated"},
        "work_authorization":{"confirmed","ineligible"},
        "compensation":{"usable","upper_bound","lower_bound","conditional","ambiguous","contradictory","missing"}
    }
    for key in (*allowed,"region","city","sponsorship","authorization"):
        if key in filters:
            values = labels(filters[key])
            if key in TERMS:
                require(all(re.fullmatch(TERMS[key], word) for word in values-{"unknown"}))
            elif key not in ("region","city"):
                require(values <= allowed[key] | {"unknown"})
            filters[key] = sorted(values)
    if "prefer" in filters:
        labels(filters["prefer"])
        filters["prefer"] = [norm(item) for item in filters["prefer"]]
        for item in filters["prefer"]:
            field, _, value = item.partition(":")
            require(field in ("city","region","country") and view_value(value)
                    and value == value.strip() and ":" not in value)
            if field == "country":
                require(value in allowed["country"])
    require(not ("max_days" in filters and "unknown" in filters.get("publication",[])))
    require(opts.get("sort","score") in ("score","coverage","published","country","region","title","company"))
    require(opts.get("direction","desc") in ("asc","desc"))
    return f"-{slot:02d}", opts


def view_value(value):
    """Normalize display keys only. Numeric zero is a known value."""
    if isinstance(value, str):
        value = norm(value)
        if value in ("", "unknown"):
            return None
    return value


def opportunities(report, opts):
    """Select only display rows. Denominators and scores stay canonical."""
    if not opts:
        return report["rankings"]
    require(opts["domain"] == report["domain"])
    filters = opts.get("filters", {})
    cutoff = date.fromisoformat(filters["as_of"]) if "as_of" in filters else None
    market = report["market"]
    metadata = {v["ref"]:v for v in report["gaps"]["vacancies"]}
    facts = {ref:{} for ref in metadata}
    for key in ("country","region","industry","role","experience"):
        for value,group in market["dimensions"][key]["groups"].items():
            label = view_value(value)
            for ref in group["refs"]:
                facts[ref].setdefault(key,set()).add("unknown" if label is None else label)
            for field,items in group.get("conditions",{}).items():
                if key == "country" and field in ("authorization","sponsorship"):
                    for claim,item in items["groups"].items():
                        for ref in item["refs"]:
                            facts[ref][field] = {claim}
    sort = opts.get("sort","score")
    known, unknown = [], []
    for job in report["rankings"]:
        ref = job["ref"]
        info = facts[ref]
        info["city"] = {view_value(market["evidence"][ref].get("city")) or "unknown"}
        published = view_value(metadata[ref]["published"])
        comp = market["evidence"][ref]["compensation"]
        kind = comp["classification"]
        info.update(publication={"dated" if published else "unknown"},
                    work_authorization={job["eligibility"]["work_authorization"]},
                    compensation={"usable" if comp["included_in_statistics"] else kind})
        if kind in ("missing","ambiguous","contradictory"):
            info["compensation"].add("unknown")
        if any(not info.get(key,{"unknown"}).intersection(values)
               for key,values in filters.items() if key != "prefer" and isinstance(values,list)):
            continue
        if cutoff and (not published or not 0 <= (cutoff-date.fromisoformat(published)).days <= filters["max_days"]):
            continue
        if any(key in filters and (view_value(job[field]) is None or job[field] < filters[key])
               for key,field in (("min_score","score"),("min_coverage","coverage"))):
            continue
        value = (published if sort=="published" else next(iter(info.get("region",())),None)
                 if sort=="region" else job[sort])
        value = view_value(value)
        if value is None:
            unknown.append(job)
        else:
            known.append((value,job))
    known.sort(key=lambda pair:pair[1]["ref"])
    known.sort(key=lambda pair:pair[0], reverse=opts.get("direction","desc")=="desc")
    preferences = [item.split(":",1) for item in filters.get("prefer",[])]
    if preferences:
        def priority(pair):
            info = facts[pair[1]["ref"]]
            return next((i for i,(field,value) in enumerate(preferences)
                         if value in info.get(field,())),len(preferences))
        known.sort(key=priority)
    return [job for _,job in known] + sorted(unknown,key=lambda job:job["ref"])


def render(report, opts=None):
    """Internal view of the Analyzer's own v1 object, never arbitrary parsed JSON."""
    require(report["schema"] == REPORT+".intelligence.v1")
    n, jobs, gaps, market = (report[k] for k in ("sample_size","rankings","gaps","market"))
    pay = market["compensation"]
    by_ref = {v["ref"]:v for v in gaps["vacancies"]}
    require(len(jobs) == n == len(by_ref) == gaps["sample_size"] == market["sample_size"]
            and set(by_ref) == set(market["evidence"]) == {j["ref"] for j in jobs})
    digest = b64encode(sha256(CSS.encode()).digest()).decode()
    out = [f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'sha256-{digest}'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Career intelligence · {text(LABEL)}</title><style>{CSS}</style></head>
<body><aside><div class="brand"><b>▥</b> Career Atlas</div><nav>"""]
    add = out.append
    for i, label in enumerate(SECTIONS,1):
        add(f'<a href="#s{i}"><span>0{i}</span>{text(label)}</a>')
    add(f'</nav></aside><main><header><span class="tag">{text(LABEL.upper())}</span>'
        '<mark>Offline · Production disabled</mark></header>')
    add(f'<section id="s1"><h1>Job intelligence</h1><p>Domain · {text(report["domain"])} · Historical vacancies only</p>')
    eligible = Counter(j["eligibility"]["status"] for j in jobs)
    add('<div class="grid stats">')
    for label, value in (("Unique vacancies",n),("Eligibility unknown",eligible["unknown"]),
                         ("Explicit skill demand",gaps["with_demand"]),("Usable pay",pay["usable"]["count"])):
        add(f"<article><small>{label}</small><strong>{text(value)}</strong></article>")
    add('</div><div class="grid">')
    add(bars("Suitability score", [(label,sum(lo <= j["score"] < hi for j in jobs))
              for label,lo,hi in [("75–100",75,101),("50–<75",50,75),("Below 50",0,50)]],n))
    add(bars("Eligibility",[(k.title(),eligible[k]) for k in ("confirmed","unknown","ineligible")],n))
    add('</div>')
    if jobs:
        add(f'<p class="space">Highest suitability · {text(jobs[0]["title"])} · {text(jobs[0]["score"])}/100</p>')
    if gaps["priorities"]:
        add(f'<p>First learning priority · {text(gaps["priorities"][0]["skill"])}</p>')
    add('</section><section id="s2"><h2>Ranked opportunities</h2>')
    add("<p>Expand a vacancy for scoring evidence. Full sample statistics above include vacancies hidden by list filters.</p>")
    visible = opportunities(report, opts)
    if not opts:
        add(f'<p>Showing {len(visible)} of {n}</p>')
    if opts:
        add(f'<p>Showing {len(visible)} of {n} · Geographic preferences first when set · Sort: {text(opts.get("sort","score"))} '
            f'{text(opts.get("direction","desc"))} · Unknown values last</p>')
        criteria = " · ".join(f"{text(k.replace('_',' '))}: {names(v) if isinstance(v,list) else text(v)}"
                              for k,v in sorted(opts.get("filters",{}).items()))
        add(f'<p>List filters: {criteria or "None"}. All other sections use the full analytical sample.</p>')
    if not visible:
        add("<p>No matching vacancies.</p>")
    for j in visible:
        ref = j["ref"]
        evidence = market["evidence"][ref]
        comp = evidence["compensation"]
        add(f'''<details><summary><b>{text(j["score"])}/100</b> · {text(j["title"])} — {text(j["company"])}
        <br><small>{text(ref)} · City: {text(evidence["city"])} · Region: {text(evidence["region"])} · {text(j["country"])} · Eligibility {text(j["eligibility"]["status"])}
        · Evidence coverage {text(j["coverage"])}% · Mandatory gaps: {names(j["mandatory_gaps"])}</small></summary>''')
        add(f'<p>Advertised pay: {text(comp["structured"])} · {text(comp["classification"])} · '
            f'Review reasons: {names(comp["manual_review"])}</p>'
            f'<p>Pay excerpts: {names(comp["excerpts"])}</p>'
            f'<p>Source: <code>{text(evidence["listing"])}</code><br>'
            f'Application: <code>{text(evidence["application"])}</code></p>')
        if "review_only" in j:
            label = "Manual review only" if j["review_only"] else "Screened observation"
            add(f'<p>{label} · Application readiness: {text(j["application_readiness"])} · '
                f'Freshness: {text(j["freshness"])}</p>')
        if opts:
            add(f'<p>Published: {text(by_ref[ref]["published"])} · Experience: {text(by_ref[ref]["experience"])} · '
                f'Profile work authorization: {text(j["eligibility"]["work_authorization"])} · '
                f'Advertised sponsorship (raw): {text(j["eligibility"]["sponsorship"])}</p>')
        add(table(("Component","Score / 100","Weight (%)"),((k,v,report["weights"][k]) for k,v in j["components"].items())))
        add(f'<p>Unknown components: {names(j["unknown"])} · Uncertainty: {names(j["uncertainty"])}</p>')
        add(f'<p>Skill evidence: {names([k+" — "+v["status"] for k,v in by_ref[ref]["skills"].items()])}</p>')
        if comp["manual_review"] or (not comp["structured"] and comp["classification"] != "missing"):
            add(f'<p>Original description for review: {text(comp["description"])}</p>')
        add(f'<p>Collected {text(evidence["retrieved"])} · Current verification {text(evidence["current_verification"])}</p></details>')
    add('</section><section id="s3"><h2>Skill development</h2><h3>Learning priorities</h3>')
    add(table(("Skill","Priority / 100","Supporting vacancies"),((p["skill"],p["score"],len(p["vacancies"])) for p in gaps["priorities"])))
    add(f'<h3>Historical demand · {text(gaps["with_demand"])} of {text(n)} vacancies with evidence</h3>')
    add(table(("Skill","Mandatory","Preferred","Share (%)"),((v["skill"],v["mandatory"],v["preferred"],v["percent"]) for v in gaps["market"])))
    add('</section><section id="s4"><h2>Market intelligence</h2><p>Groups may overlap. Counts use the selected historical sample.</p><div class="grid">')
    for key in ("country","region","industry","role","experience"):
        dim = market["dimensions"][key]
        pairs = [(k,v["count"]) for k,v in sorted(dim["groups"].items())]
        add(bars(key.title(), pairs+[("Missing or unresolved",dim["missing_or_unresolved"]["count"])],n))
    add('</div></section><section id="s5"><h2>Advertised compensation</h2>')
    add(f'<p>Usable: {text(pay["usable"]["count"])} / {text(n)} · Unresolved: {text(pay["unresolved"]["count"])}</p>')
    for warning in market["limitations"]:
        add(f'<div class="note">{text(warning)}</div>')
    add(table(("Classification","Vacancies","Share (%)"),((k,v["count"],v["percent"]) for k,v in sorted(pay["classifications"].items()))))
    add(table(("Currency / period","Tax / basis","Type","Sample","Min","Median or endpoint medians","Max"),
              ((g["currency"]+" / "+g["period"],g["tax"]+" / "+g["basis"],g["kind"],
                str(g["count"])+(" · small" if g["small_sample"] else ""),g["minimum"],
                g["median"] if g["kind"]=="point" else f'{g["median_minimum"]} – {g["median_maximum"]}',g["maximum"])
               for g in pay["groups"])))
    identity = "Synthetic profile slot "+text(opts["profile"]) if opts else "No candidate identifier in this report."
    add(f'''</section><section id="s6"><h2>Profile</h2><article>Synthetic candidate · {text(report["domain"])}
    <p>{identity}</p><p>Filters: {text(gaps["filters"])}</p></article></section>
    <section id="s7"><h2>Security &amp; data</h2><article><mark>Production disabled</mark>
    <p class="space">{text(gaps["freshness"])}</p><p>Conflicting listings excluded: {text(gaps["conflicting_listings"])}</p>
    <p>{text(report["schema"])} · Importer snapshot SHA-256</p><code>{text(report["snapshot_sha256"])}</code>
    </article></section></main></body></html>''')
    return "".join(out).encode("utf-8")


def publish(source, report, canonical, opts=None):
    # Compare bounded bytes before rendering. Never deserialize a supplied report.
    with checked(source).open("rb") as stream:
        require(stream.read(len(canonical)+1) == canonical)
    data = render(report, opts)
    directory = output_directory()
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(directory, flags)
    try:
        info = os.fstat(fd)
        require(os.path.samestat(info, Path.cwd().stat()) and info.st_uid == os.geteuid()
                and stat.S_IMODE(info.st_mode) == 0o700)
        last = 0
        for entry in os.listdir(fd):
            match = re.fullmatch(r"dashboard(?:-([0-9]{6}))?\.html", entry)
            item = os.stat(entry,dir_fd=fd,follow_symlinks=False)
            require(match and stat.S_ISREG(item.st_mode) and item.st_uid == os.geteuid()
                    and item.st_nlink == 1 and stat.S_IMODE(item.st_mode) == 0o600)
            last = max(last,int(match[1] or "1"))
        require(last < 999999)
        name = f"dashboard-{last+1:06d}.html" if last else "dashboard.html"
        pending = ".pending-"+os.urandom(16).hex()
        mode = os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW
        tmp = os.open(pending,mode,0o600,dir_fd=fd)
        try:
            with os.fdopen(tmp,"wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.link(pending,name,src_dir_fd=fd,dst_dir_fd=fd,follow_symlinks=False)
        finally:
            os.unlink(pending,dir_fd=fd)
        os.fsync(fd)
        return name
    finally:
        os.close(fd)


def output_directory():
    # The sealed Analyzer installation determines the only permitted slot.
    # cwd is a cross-check, never the source of the destination.
    root = checked(ROOT)
    directory = checked(root.parent/"analyzer-data")
    require(root.name == "analyzer" and checked(root/"launch.py").is_file()
            and directory == Path.cwd() and directory.resolve(strict=True) == directory
            and not os.access(root.parent, os.W_OK) and not root.parent.stat().st_mode & 0o022)
    for parent in directory.parents:
        require(parent.name.casefold() != ".git")
        for marker in (".git", "HEAD", "objects", "refs", "commondir", "gitdir", "launch.py"):
            path = parent/marker
            try:
                info = path.lstat()
            except FileNotFoundError:
                continue
            # A sandbox may mask .git with an empty read-only mount.
            require(marker == ".git" and stat.S_ISDIR(info.st_mode) and path.is_mount()
                    and not info.st_mode & 0o222 and not any(path.iterdir()))
    return directory
