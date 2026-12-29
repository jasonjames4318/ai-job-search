"""Test harness for a separate issuer. Payload stays opaque."""
from hashlib import sha256
from uuid import uuid4

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from apps.transfer.contracts import FEED, SCHEMA, LIMIT, META, encode, require, utc


def seal(payload, *, key, sequence, created, expires, approved, worker_ok):
    require(approved is True and worker_ok is True and isinstance(key, Ed25519PrivateKey))
    require(type(payload) is bytes and 0 < len(payload) <= LIMIT)
    require(type(sequence) is int and 0 < sequence < 2**63)
    require(0 < (utc(expires) - utc(created)).total_seconds() <= 86400)
    manifest = encode(dict(protocol=1, schema=SCHEMA, feed=FEED, batch=uuid4().hex,
                           sequence=sequence, created=created, expires=expires,
                           length=len(payload), digest=sha256(payload).hexdigest(),
                           key_id=sha256(key.public_key().public_bytes_raw()).hexdigest()))
    require(len(manifest) <= META)
    return {"manifest.json": manifest, "manifest.sig": key.sign(manifest), "records.json": payload}
