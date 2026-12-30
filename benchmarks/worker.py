"""Internal benchmark worker. Only fixed synthetic workloads."""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLOCK = time.perf_counter
CPU = time.process_time
ORIGIN = "https://careers.example.invalid"
AS_OF = "2026-03-30"
TITLES = ("Junior Power Electronics Engineer", "Power Converter Design Engineer",
          "Power Electronics Hardware Engineer", "Gate Driver Design Engineer")
SKILLS = ("IGBT, PCB and SiC", "GaN, MOSFET and gate driver",
          "MATLAB, PLECS and Simulink", "analog electronics and hardware testing")
CITIES = ("Milano", "Torino", "Bergamo", "Brescia", "Roma", "Genova", "Bologna")


def require(ok):
    if not ok:
        raise ValueError("unexpected synthetic result")


def record(index):
    i = index - int(index % 10 == 9)
    title = TITLES[i % len(TITLES)]
    detail = ("Design and test isolated power converters for industrial drives. "
              "Review thermal margins, debug boards and document laboratory results. ")
    body = (f"Project {i}. Skills: {SKILLS[i//3 % 4]}. " +
            (f"Requires {i%4} years of experience. " if i % 5 else "") +
            (f"Salary EUR {36000 + (i%21)*1000} annually. " if i % 3 == 0 else "") +
            detail * (1, 2, 4, 8, 12)[i//7 % 5])
    result = {"@type": "JobPosting", "title": title, "description": body,
              "identifier": {"value": str(i)}, "hiringOrganization": {"name": "Synthetic Workshop"},
              "jobLocation": {"address": {"addressLocality": CITIES[i % 7], "addressCountry": "IT"}},
              "datePosted": f"2026-03-{10+i%20:02d}"}
    if i % 2:
        result["validThrough"] = "2026-05-01"
    return result


def prepare(n):
    cfg = json.loads((ROOT / "config/search/international.json").read_text())
    cfg.update(limit=n, sources={"Demo": dict(kind="employer", url=ORIGIN+"/index",
               countries=["IT"], employer_names=["Synthetic Workshop"])})
    Path("rules.json").write_text(json.dumps(cfg))
    Path("dis").mkdir()
    Path("detaildata").mkdir()
    with Path("dis/Demo").open("w") as index:
        for i in range(n):
            url = ORIGIN + "/jobs/" + str(i)
            index.write(f"<loc>{url}</loc>\n")
            page = '<script type="application/ld+json">' + json.dumps(record(i)) + '</script>'
            Path(f"detaildata/{i}").write_text(url + "\n" + page)


def storage(path):
    files = [p for p in path.rglob("*") if p.is_file()]
    return sum(p.stat().st_size for p in files), sum(p.stat().st_blocks * 512 for p in files)


def timed(metrics, label, fn):
    def measure(*args, **kwargs):
        w, c = CLOCK(), CPU()
        result = fn(*args, **kwargs)
        metrics[label+"_cpu_s"] = metrics.get(label+"_cpu_s", 0) + CPU()-c
        metrics[label+"_s"] = metrics.get(label+"_s", 0) + CLOCK()-w
        return result
    return measure


def collect(n, out):
    from tools import discover_jobs as jobs
    import contextlib
    import io
    # In-process observation only. Original functions receive every call unchanged.
    for name in ("evaluate", "reconcile", "summary"):
        setattr(jobs, name, timed(out, name, getattr(jobs, name)))
    with contextlib.redirect_stdout(io.StringIO()):
        jobs.main(["--as-of", AS_OF, "--config", "rules.json", "--country", "IT", "--output", "reports"],
                  cache_root=Path.cwd(), reports=Path.cwd())


def export(n, out):
    from apps.collector.export import project, batch
    from apps.transfer.contracts import LIMIT
    rows = json.loads(Path("reports/jobs.json").read_text())
    require(len(rows) == n*9//10 and all(r["skills"] and r["direct"] for r in rows))
    Path("export").mkdir()
    for start in range(0, len(rows), 1000):
        payload = batch([project(r, source="Demo", retrieved=AS_OF+"T00:00:00Z",
                                 description=record(int(r["req"]))["description"])
                         for r in rows[start:start+1000]])
        require(len(payload) <= LIMIT)
        Path(f"export/{start//1000}").write_bytes(payload)


def validate(n, out):
    from apps.gateway.validator import normalize
    Path("validated").mkdir()
    for path in sorted(Path("export").iterdir()):
        raw = path.read_bytes()
        normalized = normalize(raw)
        require(normalized == raw)
        (Path("validated")/path.name).write_bytes(normalized)


def seal(n, out):
    from apps.issuer.seal import seal as sign
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from datetime import datetime, timezone, timedelta
    key = Ed25519PrivateKey.generate()
    Path("pin").write_bytes(key.public_key().public_bytes_raw())
    now = datetime.now(timezone.utc).replace(microsecond=0)
    def utc(t):
        return t.strftime("%Y-%m-%dT%H:%M:%SZ")
    for path in sorted(Path("validated").iterdir()):
        package = sign(path.read_bytes(), key=key, sequence=int(path.name)+1,
                       created=utc(now), expires=utc(now+timedelta(hours=1)), approved=True, worker_ok=True)
        directory = Path("media")/path.name
        directory.mkdir(parents=True)
        for name, value in package.items():
            (directory/name).write_bytes(value)


def ingest(n, out):
    from apps.analyzer import importer
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    key = Path("pin").read_bytes()
    verifier = Ed25519PublicKey.from_public_bytes(key)
    verify = timed(out, "signature", verifier.verify)
    importer.persist = timed(out, "persist", importer.persist)
    paths = sorted(Path("media").absolute().iterdir())
    out["batches"] = len(paths)
    out["accepted"] = 0
    for path in paths:
        # Additional independent verification for a direct primitive timing.
        verify((path/"manifest.sig").read_bytes(), (path/"manifest.json").read_bytes())
        result = importer.import_demo(path, pinned_key=key)
        out["accepted"] += result["accepted"]
    require(out["accepted"] == n*9//10)


def analyze(n, out):
    from apps.analyzer.__main__ import demo
    from apps.runtime import read_config
    summary = demo(read_config(ROOT/"config/analyzer.json"), None)
    require(summary["project_count"] == 2)


def main():
    import os
    import sysconfig
    require(sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode)
    stage, count, start = sys.argv[1:]
    n = int(count)
    require(n in (100,1000,10000))
    require(Path.cwd().parent == ROOT/".job-private/tmp")
    def deny(event, args):
        if event.startswith(("socket.", "subprocess.", "os.system", "os.exec", "os.spawn", "os.fork")):
            raise SystemExit(90)
    sys.addaudithook(deny)
    sys.path.insert(0, str(ROOT))
    from apps import runtime
    runtime.ROOT = Path.cwd()/"offline"
    if stage == "prepare":
        prepare(n)
        print("{}")
        return
    if stage == "collect":
        from tools import discover_jobs
        import contextlib, io
    elif stage == "export":
        from apps.collector import export as projection
    elif stage == "validate":
        from apps.gateway import validator
    elif stage in ("seal","import"):
        sys.path.append(sysconfig.get_path("purelib"))
        from cryptography.hazmat.primitives.asymmetric import ed25519
        if stage == "seal":
            from apps.issuer import seal as issuer
        else:
            from apps.analyzer import importer
    elif stage == "analyzer":
        from apps.analyzer import __main__
    tasks = {"collect":collect,"export":export,"validate":validate,"seal":seal,"import":ingest,"analyzer":analyze}
    out = {"startup_s":CLOCK()-float(start)}
    w, c = CLOCK(), CPU()
    tasks[stage](n,out)
    out.update(cpu_s=CPU()-c, wall_s=CLOCK()-w)
    out["peak_KiB"] = int(Path("/proc/self/status").read_text().split("VmHWM:")[1].split()[0])
    out["units"] = 1 if stage == "analyzer" else n if stage == "collect" else n*9//10
    out["units_s"] = out["units"]/out["wall_s"]
    if stage == "collect":
        audit = json.loads(Path("reports/source-coverage.json").read_text())[0]
        require(audit["mode"]=="replay" and not audit["errors"] and audit["records"]==n)
        rejected = json.loads(Path("reports/excluded.json").read_text())
        require(len(rejected)==n//10 and all(r["reason"]=="duplicate" for r in rejected))
        out["input_bytes"], out["input_allocated"] = storage(Path("detaildata"))
    if stage == "import":
        import sqlite3
        from apps.analyzer.public_store import database
        db = sqlite3.connect(database().as_uri()+"?mode=ro", uri=True)
        try:
            require(db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == n*9//10)
            require(db.execute("SELECT COUNT(*) FROM batches").fetchone()[0] == out["batches"])
        finally:
            db.close()
    dest = {"collect":"reports","export":"export","validate":"validated","seal":"media","import":"offline"}
    if stage in dest:
        out["bytes"], out["allocated"] = storage(Path(dest[stage]))
    print(json.dumps(out))


if __name__ == "__main__":
    import json
    main()
