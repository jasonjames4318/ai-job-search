"""Offline-only synthetic page adapters. URLs are evidence, never requests."""
from html import unescape
import json
import re
from urllib.parse import urlsplit

from apps.runtime import unique
from apps.transfer.contracts import require
from tools.discovery.filtering import guard, safe_url, verdict
from tools.discovery.sources import postings

SOURCES = ("employer", "greenhouse", "lever")


def decode(raw):
    def invalid(_):
        raise ValueError("invalid numeric value")
    # Bound nested page data before invoking the JSON decoder.
    if isinstance(raw, bytes):
        raw = raw.decode("utf8")
    depth = 0
    quote = escape = False
    for char in raw:
        if quote:
            if escape:
                escape = False
            elif char == chr(92):
                escape = True
            elif char == '"':
                quote = False
        elif char == '"':
            quote = True
        elif char in "[{":
            depth += 1
            require(depth <= 16)
        elif char in "]}":
            depth -= 1
    return json.loads(raw, object_pairs_hook=unique, parse_constant=invalid, parse_float=invalid)


def link(url):
    require(safe_url(url) and urlsplit(url).hostname.endswith(".invalid"))
    return url


def adapt(page):
    """Return one normalized discovery input per synthetic detail page."""
    kind = page["adapter"]
    require(kind in SOURCES)
    if kind == "employer":
        url, markup = link(page["url"]), page["html"]
        require(set(page) <= {"adapter", "url", "html", "application"})
        require(isinstance(markup, str) and len(markup.encode()) <= 24576)
        blocks = re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', markup, re.I | re.S)
        require(len(blocks) == 1)
        data = decode(blocks[0])
        require(isinstance(data, dict) and data.get("@type") == "JobPosting" and "@graph" not in data)
        job, = postings(markup, url)
        job["apply"] = page.get("application") or job.get("apply")
        job["education"] = data.get("educationRequirements")
        job["experience_detail"] = data.get("experienceRequirements")
    else:
        require(set(page) == {"adapter", "posting", "country", "employer"})
        p = page["posting"]
        require(type(p["id"]) in (str, int))
        job = dict(country=page["country"], company=page["employer"], req=str(p["id"]),
                   posted=None, expires=None, salary=None)
        if kind == "greenhouse":
            job.update(title=p["title"], location=p["location"]["name"],
                       description=unescape(p["content"]), url=p["absolute_url"],
                       posted=p.get("first_published"))
        else:
            job.update(title=p["text"], location=p["categories"]["location"],
                       description=p["descriptionPlain"], url=p["hostedUrl"], apply=p.get("applyUrl"))
        # updated_at and createdAt do not establish original publication.
    link(job["url"])
    if job.get("apply") is not None:
        link(job["apply"])
    for key in ("company", "country", "title", "location", "description"):
        value = job[key]
        require(isinstance(value, str) and value.strip() and
                len(value.encode()) <= (16384 if key == "description" else 512))
    for key in ("education", "experience_detail"):
        if job.get(key) is not None:
            require(isinstance(job[key], str) and len(job[key].encode()) <= 1024)
            job["description"] += ". " + job[key]
    require(len(job["description"].encode()) <= 16384)
    if job.get("req"):
        require(re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", job["req"]))
    if job.get("salary") is not None:
        amount = job["salary"]["value"]
        if isinstance(amount, dict):
            require(all(type(v) in (str, int) for v in amount.values()))
        else:
            require(type(amount) in (str, int))
    return job


EVIDENCE = {
    "education": r"degree|bachelor|master|diplom|laurea|abschluss|diplôme|licence|opleiding|ingenjörsexamen",
    "language": r"english|german|italian|french|dutch|deutsch|englisch|inglese|italiano|fran[cç]ais|anglais|nederlands|engels|swedish|svenska",
    "sponsorship": r"sponsor|visa|visum|visto di lavoro",
    "authorization": r"right to work|work permit|work authori|arbeitserlaubnis|arbeitsbewilligung|permesso di lavoro|autorisation de travail|werkvergunning",
    "nationality": r"citizenship|nationality|nationals only|staatsbürgerschaft|citoyenneté|cittadinanza",
    "relocation": r"relocat|trasferimento|umzug|déménagement|verhuizing",
    "compensation": r"(?:€|£|\$|CHF|EUR|GBP|AUD|SEK|NOK|DKK)\s*\d|\d\s*(?:€|CHF|EUR|GBP|AUD|SEK|NOK|DKK)",
}


def enrich(job, row):
    clean, flags = guard(unescape(job["description"]), "auto")
    require(verdict(flags).startswith("posting_guard: clean"))
    body = " ".join(clean.split())
    clauses = re.split(r"(?<=[.!?;])\s+", body)
    for field, pattern in EVIDENCE.items():
        matches = [part for part in clauses if re.search(pattern, part, re.I)]
        if matches:
            row[field] = " ".join(matches)
        else:
            row.setdefault(field, None)
    if job.get("education"):
        row["education"] = job["education"]
    row["salary"] = row["salary"] or row["compensation"]
    visa = row.pop("visa", None)
    row["sponsorship"] = row["sponsorship"] or visa
    if row.get("experience") == row["title"]:
        row["experience"] = None
    row["description"] = body
