"""Disposable worker logic only. No signing or persistent storage."""
from apps.transfer.contracts import encode, records


def normalize(snapshot):
    return encode({"records": records(snapshot)})
