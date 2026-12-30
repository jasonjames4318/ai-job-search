"""Read only a deployment-pinned snapshot of the synthetic Importer's closed DB."""
from contextlib import closing
from hashlib import sha256
import os
import sqlite3

from apps.runtime import ROOT, checked, read_config, storage
from apps.transfer.contracts import FEED, LIMIT, encode, records, require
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


def main(*, gaps=False, market=False):
    try:
        base = storage("analyzer", "analyzer")
        require(base.is_dir() and base.stat().st_mode & 0o077 == 0)
        config = read_config(ROOT/"config/domains.json")
        jobs = imported(base/"imported.sqlite", config["snapshot_sha256"])
        if market:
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
                require(type(profile) is dict)
                ranking_profile = {k:v for k,v in profile.items() if k not in ("missing_skills","proficiency")}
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
        print(readable(report) if gaps or market else "Synthetic ranking saved offline")
    except (ValueError, KeyError, TypeError, AttributeError, OSError, RecursionError, sqlite3.Error):
        raise SystemExit("Unsafe or invalid ranking inputs or output slot") from None
