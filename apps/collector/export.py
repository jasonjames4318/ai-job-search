"""Project a Phase 2 row plus original public evidence. Never export the full row."""
from apps.transfer.contracts import OPTIONAL, encode, records


def project(row, *, source, retrieved, description):
    result = {k: row.get(k) for k in ("req", "company", "title", "location",
                                      "country", "listing", *OPTIONAL)}
    result["sponsorship"] = result["sponsorship"] or row.get("visa")
    result["salary"] = result["salary"] or row.get("compensation")
    result.update(source=source, retrieved=retrieved, description=description)
    return result


def batch(rows):
    raw = encode({"records": rows})
    records(raw)
    return raw
