"""Summarize synthetic project evidence without evaluating job fit."""
from collections import Counter
import re


def labels(values):
    if not isinstance(values, list) or not 1 <= len(values) <= 64:
        raise ValueError("invalid skill list")
    if any(not isinstance(v, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 +.#/-]{0,39}", v)
           or v != v.strip() for v in values):
        raise ValueError("invalid skill label")
    return {v.casefold() for v in values}


def summarize(data):
    if (not isinstance(data, dict) or set(data) != {"synthetic", "skills", "projects"}
            or data["synthetic"] is not True):
        raise ValueError("synthetic fixture required")
    declared = labels(data["skills"])
    projects = data["projects"]
    if not isinstance(projects, list) or len(projects) > 100:
        raise ValueError("invalid projects")
    counts = Counter()
    for project in projects:
        if not isinstance(project, dict) or set(project) != {"skills"}:
            raise ValueError("invalid project")
        counts.update(labels(project["skills"]))
    return {"schema": "analyzer.summary.v1", "synthetic": True,
            "project_count": len(projects), "projects_per_skill": dict(counts),
            "without_project_evidence": sorted(declared - counts.keys())}
