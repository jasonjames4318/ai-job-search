"""Dedicated synthetic public database. No private analyzer tables."""
import sqlite3
import stat

from apps.runtime import checked, storage
from apps.transfer.contracts import MODE, encode, require
from .quarantine import reasons


def database():
    base = storage("analyzer", "analyzer") / ("public-"+MODE)
    checked(base)
    for suffix in ("-journal", "-wal", "-shm"):
        checked(base / ("jobs.sqlite" + suffix))
    return checked(base / "jobs.sqlite")


def directory_chain(path, *, allow_missing=False):
    """Check existing ancestors strictly. Append only genuinely absent suffixes."""
    checked(path)
    existing = path
    while True:
        try:
            info = existing.lstat()
        except FileNotFoundError:
            if not allow_missing or existing == existing.parent:
                raise
            existing = existing.parent
        else:
            require(stat.S_ISDIR(info.st_mode))
            break
    canonical = existing.resolve(strict=True) / path.relative_to(existing)
    require(str(canonical) == str(path))
    identities = []
    for item in (existing, *existing.parents):
        info = item.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_ino != 0)
        identities.append((info.st_dev, info.st_ino))
    return existing, identities


def separated_database(media):
    target = database()
    base = target.parent
    require(not media.is_relative_to(base) and not base.is_relative_to(media))
    _, source_ids = directory_chain(media)
    existing, dest_ids = directory_chain(base, allow_missing=True)
    # Detect aliases even when the path strings differ. A missing destination
    # cannot contain existing media, but an existing ancestor may be the media.
    require(source_ids[0] not in dest_ids)
    if existing == base:
        require(dest_ids[0] not in source_ids)
    return target


def persist(manifest, rows, timestamp, *, media):
    target = separated_database(media)
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(separated_database(media) == target)
    db = sqlite3.connect(target, isolation_level=None, timeout=5)
    try:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA synchronous=FULL")
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS batches(
            batch TEXT PRIMARY KEY, feed TEXT, seq INTEGER, digest TEXT, imported TEXT,
            UNIQUE(feed, seq))""")
        db.execute("""CREATE TABLE IF NOT EXISTS jobs(
            batch TEXT, source TEXT, req TEXT, body BLOB, quarantine TEXT,
            PRIMARY KEY(batch, source, req))""")
        feed, batch = manifest["feed"], manifest["batch"]
        maximum = db.execute("SELECT COALESCE(MAX(seq),0) FROM batches WHERE feed=?", (feed,)).fetchone()[0]
        require(manifest["sequence"] > maximum)
        require(not db.execute("SELECT 1 FROM batches WHERE batch=?", (batch,)).fetchone())
        held = 0
        for row in rows:
            flags = reasons(row)
            held += bool(flags)
            db.execute("INSERT INTO jobs VALUES(?,?,?,?,?)",
                       (batch, row["source"], row["req"], encode(row), ",".join(flags)))
        db.execute("INSERT INTO batches VALUES(?,?,?,?,?)",
                   (batch, feed, manifest["sequence"], manifest["digest"], timestamp))
        db.execute("COMMIT")
        return {"accepted": len(rows) - held, "quarantined": held}
    finally:
        # Closing without COMMIT rolls back even on interruption.
        db.close()
