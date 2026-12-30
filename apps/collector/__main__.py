"""Offline-only Phase 2 exercise with an ephemeral synthetic source."""
from contextlib import redirect_stdout
from datetime import date
from io import StringIO
import json

from apps.runtime import ROOT, read_config, run
from tools import discover_jobs

ORIGIN = "https://careers.example.invalid"


def demo(config, scratch):
    fixture = config["fixture"]
    if not isinstance(fixture, dict) or set(fixture) != {"title", "employer", "posted", "description"}:
        raise ValueError("invalid fixture")
    for value in fixture.values():
        if (not isinstance(value, str) or not value.strip() or len(value) > 2048
                or not value.isprintable() or "<" in value or ">" in value):
            raise ValueError("invalid text")
    if date.fromisoformat(fixture["posted"]) > date.fromisoformat(config["as_of"]):
        raise ValueError("future posting")
    rules = read_config(ROOT / "config/search/international.json")
    rules["sources"] = {"Demo": {"kind": "employer", "url": ORIGIN + "/index",
                                 "countries": ["IT"], "employer_names": [fixture["employer"]]}}
    settings = scratch / "rules.json"
    settings.write_text(json.dumps(rules), encoding="utf-8")
    page = ORIGIN + "/jobs/77"
    record = {"@type": "JobPosting", "title": fixture["title"],
              "identifier": {"value": "77"}, "description": fixture["description"],
              "hiringOrganization": {"name": fixture["employer"]},
              "datePosted": fixture["posted"],
              "jobLocation": {"address": {"addressCountry": "IT", "addressLocality": "Milano"}}}
    (scratch / "dis").mkdir()
    (scratch / "detaildata").mkdir()
    (scratch / "dis/Demo").write_text("<loc>" + page + "</loc>", encoding="utf-8")
    markup = '<script type="application/ld+json">' + json.dumps(record) + '</script>'
    (scratch / "detaildata/77").write_text(page + "\n" + markup, encoding="utf-8")
    with redirect_stdout(StringIO()):
        discover_jobs.main(["--config", str(settings), "--as-of", config["as_of"],
                            "--country", "IT", "--output", "demo"],
                           cache_root=scratch, reports=scratch)
    audit = read_config(scratch / "demo/source-coverage.json")
    jobs = read_config(scratch / "demo/jobs.json")
    if len(audit) != 1 or audit[0]["errors"] or audit[0]["mode"] != "replay" or len(jobs) != 1:
        raise ValueError("incomplete replay")
    return {"schema": "collector.summary.v1", "synthetic": True,
            "records": len(jobs), "country": jobs[0]["country"], "status": jobs[0]["status"]}


if __name__ == "__main__":
    import sys
    if "--discover" in sys.argv[1:]:
        from .discovery import main
        main()
    else:
        run("collector", "--offline", demo)
