"""Development fixture generator. Run with python3 -m tests.synthetic_pages 100."""
import argparse
import json

from benchmarks.worker import record, ORIGIN

COUNTRIES = dict(IT="Milano", CH="Zürich", NL="Delft", DE="Berlin", AT="Graz",
                 AU="Sydney", DK="Aarhus", SE="Lund", NO="Oslo", BE="Gent",
                 IE="Cork", FI="Espoo", GB="Bristol", FR="Lyon")
EVIDENCE = (
    "Laurea in ingegneria. Inglese B2 richiesto. Permesso di lavoro richiesto.",
    "Bachelor required. English required. Visa sponsorship available. Right to work required.",
    "Bachelorabschluss erforderlich. Deutsch B2. Arbeitserlaubnis erforderlich.",
    "Diplôme requis. Français B2. Autorisation de travail requise.",
)


def page(index):
    job = record(index)
    i = int(job["identifier"]["value"])
    country = list(COUNTRIES)[(i-i//10) % len(COUNTRIES)]
    location = COUNTRIES[country]
    job["jobLocation"]["address"].update(addressCountry=country, addressLocality=location)
    job["description"] += EVIDENCE[i % 4]
    company = job["hiringOrganization"]["name"]
    # Every tenth input repeats a stable ID on a different listing URL.
    if i % 5 == 1:
        return dict(adapter="greenhouse", country=country, employer=company,
                    posting=dict(id=i, title=job["title"], location=dict(name=location),
                                 absolute_url=f"https://boards.example.invalid/jobs/{index}",
                                 first_published=job["datePosted"], content=job["description"]))
    if i % 5 == 2:
        return dict(adapter="lever", country=country, employer=company,
                    posting=dict(id=str(i), text=job["title"], categories=dict(location=location),
                                 hostedUrl=f"https://ats.example.invalid/jobs/{index}",
                                 applyUrl=f"https://ats.example.invalid/jobs/{i}/apply",
                                 descriptionPlain=job["description"]))
    return employer(job, index)


def employer(job, index):
    return dict(adapter="employer", url=f"{ORIGIN}/jobs/{index}", application=f"{ORIGIN}/jobs/{index}/apply",
                html='<script type="application/ld+json">'+json.dumps(job, ensure_ascii=False)+'</script>')


def dataset(pages):
    return b"".join(json.dumps(p, ensure_ascii=False, sort_keys=True).encode()+b"\n" for p in pages)


if __name__ == "__main__":
    import sys
    parser = argparse.ArgumentParser()
    parser.add_argument("count", type=int, choices=(100, 1000))
    sys.stdout.buffer.write(dataset(map(page, range(parser.parse_args().count))))
