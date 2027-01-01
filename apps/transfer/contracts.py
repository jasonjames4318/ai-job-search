"""Offline jobs.v1 wire policy. No external schema resolution."""
from datetime import datetime, date, timezone
import json
import re
import unicodedata
from urllib.parse import urlsplit

from apps.runtime import unique
from apps.transfer import MODE

LIMIT = 8 * 1024 ** 2
META = 4096
# Separate reviewed direct-employer policies, never suffix or wildcard matches.
POLICIES = {
    "demo": {"Demo": ("careers.example.invalid", "Synthetic Workshop")},
    "fixture": {"Fixture": ("fixture.example.invalid", "Synthetic Workshop")},
    "public": {"Danfoss": ("jobs.danfoss.com", "Danfoss"),
               "AVL": ("jobs.avl.com", "AVL", "AVL Software and Functions GmbH"),
               "ZF": ("jobs.zf.com", "ZF"),
               "Hitachi": ("careers.hitachi.com", "Hitachi Global", "HITACHI VANTARA LLC"),
               "Schaeffler": ("jobs.schaeffler.com", "Schaeffler")},
}
HOSTS = {k:v[0] for k,v in POLICIES[MODE].items()}
FEED = {"demo":"demo.jobs","fixture":"acceptance.fixture.jobs","public":"acceptance.public.jobs"}[MODE]
LABEL = {"demo":"Synthetic demonstration", "fixture":"Synthetic test advertisements · Synthetic candidate",
         "public":"Manually supplied public advertisements · Synthetic candidate"}[MODE]
REPORT = "synthetic" if MODE == "demo" else "acceptance."+MODE
SCHEMA = "jobs.v1"
OPTIONAL = ("published", "deadline", "application", "skills", "experience",
            "language", "authorization", "sponsorship", "nationality", "relocation", "salary")
REQUIRED = {"source", "req", "title", "company", "country", "location",
            "listing", "retrieved", "description"}


if MODE != "demo":
    REQUIRED.add("input_sha256")


def require(ok):
    if not ok:
        raise ValueError("transfer rejected")


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def reject(_):
    raise ValueError("invalid number")


def parse(raw, *, manifest=False):
    require(type(raw) is bytes and 0 < len(raw) <= (META if manifest else LIMIT))
    # Bound structure before json.loads, including floods of tiny elements.
    depth = count = start = string_start = row_count = 0
    quoted = escaped = False
    for i, b in enumerate(raw):
        if quoted:
            require(i - string_start <= 32769)  # 16 KiB plus JSON escaping
            if escaped:
                escaped = False
            elif b == 92:
                escaped = True
            elif b == 34:
                quoted = False
        elif b == 34:
            string_start = i
            quoted = True
        elif b in (123, 91):
            depth += 1
            require(depth <= 6)
            if depth == 3:
                row_count += 1
                require(row_count <= 1000)
                start = i
        elif b in (125, 93):
            if depth == 3:
                require(i - start + 1 <= 65536)
            depth -= 1
            require(depth >= 0)
        elif b in (44, 58):
            count += 1
            require(count <= 120000)
    require(not quoted and depth == 0)
    obj = json.loads(raw.decode("utf-8"), object_pairs_hook=unique,
                     parse_float=reject, parse_constant=reject,
                     parse_int=(lambda s: int(s) if len(s) <= 19 else reject(s)) if manifest else reject)
    require(type(obj) is dict and encode(obj) == raw)
    return obj


def utc(s):
    require(isinstance(s, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", s))
    return datetime.fromisoformat(s[:-1]).replace(tzinfo=timezone.utc)


def text(s, limit):
    require(type(s) is str and s.strip() and len(s.encode()) <= limit)
    require(all(c in "\n\r\t" or unicodedata.category(c) not in ("Cc", "Cf", "Cs") for c in s))


def approved_employer(row):
    # Policy tuples contain one exact host followed by exact employer names.
    return row["company"] in POLICIES[MODE][row["source"]][1:]


def validate_fields(row):
    """Common shape, provenance and URL checks. Caller must enforce geography."""
    require(type(row) is dict and set(row) == REQUIRED.union(OPTIONAL))
    require(len(encode(row)) <= 65536)
    for k, v in row.items():
        if k in OPTIONAL and v is None:
            continue
        if k == "skills":
            require(type(v) is list and len(v) <= 64)
            for skill in v:
                text(skill, 128)
        else:
            text(v, 16384 if k == "description" else 2048)
    require(row["source"] in HOSTS)
    require(re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", row["req"]))
    if MODE != "demo":
        require(re.fullmatch("[0-9a-f]{64}",row["input_sha256"]))
    utc(row["retrieved"])
    for k in ("published", "deadline"):
        if row[k] is not None:
            require(date.fromisoformat(row[k]).isoformat() == row[k])
    for link in (row["listing"], row["application"]):
        if link is not None:
            require(link.isascii() and all(32 < ord(c) < 127 for c in link) and chr(92) not in link)
            if MODE != "demo":
                require(link.startswith("https://") and not re.search(r'[<>"#]|%(?![0-9A-Fa-f]{2})',link))
            u = urlsplit(link)
            require(u.scheme == "https" and u.netloc == HOSTS[row["source"]] and u.path.startswith("/"))


def validate(row):
    validate_fields(row)
    require(row["country"] in "IT CH NL DE AT AU DK SE NO BE IE FI GB FR".split())


def records(raw):
    obj = parse(raw)
    require(set(obj) == {"records"})
    rows = obj["records"]
    require(type(rows) is list and 1 <= len(rows) <= 1000)
    seen = set()
    for row in rows:
        validate(row)
        key = (row["source"], row["req"])
        require(key not in seen)
        seen.add(key)
    return rows
