"""Synthetic import only. The caller supplies trusted policy outside the media."""
from datetime import datetime, timezone
from hashlib import sha256
from os import fspath
from pathlib import Path
import re

from apps.runtime import checked
from apps.transfer.contracts import FEED, SCHEMA, LIMIT, META, parse, records, require, utc
from .public_store import persist, separated_database

FILES = {"manifest.json", "manifest.sig", "records.json"}


def read(root, name, limit):
    path = checked(root / name)
    require(path.is_file() and path.stat().st_size <= limit)
    with path.open("rb") as f:
        data = f.read(limit + 1)
    require(len(data) <= limit)
    return data


def import_demo(media, *, pinned_key):
    # Mandatory lazy dependency keeps the original analyzer demo independent.
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    root = Path(media)
    require(str(root) == fspath(media) and not root.anchor.startswith(("//", "\\\\")))
    separated_database(root)
    remaining = FILES.copy()
    for entry in root.iterdir():
        require(entry.name in remaining)
        remaining.remove(entry.name)
    require(not remaining)
    raw = read(root, "manifest.json", META)
    signature = read(root, "manifest.sig", META)
    require(type(pinned_key) is bytes and len(pinned_key) == 32 and len(signature) == 64)
    Ed25519PublicKey.from_public_bytes(pinned_key).verify(signature, raw)
    m = parse(raw, manifest=True)
    require(set(m) == {"protocol", "schema", "feed", "batch", "sequence", "created",
                       "expires", "length", "digest", "key_id"})
    require(type(m["protocol"]) is int and m["protocol"] == 1 and
            m["schema"] == SCHEMA and m["feed"] == FEED)
    require(m["key_id"] == sha256(pinned_key).hexdigest())
    require(isinstance(m["batch"], str) and re.fullmatch("[0-9a-f]{32}", m["batch"]))
    require(type(m["sequence"]) is int and 0 < m["sequence"] < 2**63)
    require(type(m["length"]) is int and 0 < m["length"] <= LIMIT)
    created, expires = utc(m["created"]), utc(m["expires"])
    now = datetime.now(timezone.utc)
    require(created <= now < expires and (expires - created).total_seconds() <= 86400)
    data = read(root, "records.json", LIMIT)
    require(len(data) == m["length"] and m["digest"] == sha256(data).hexdigest())
    rows = records(data)
    require(all(utc(r["retrieved"]) <= created for r in rows))
    return persist(m, rows, now.isoformat(), media=root)
