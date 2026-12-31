"""One isolated synthetic size per process. Setup excluded from timings."""
from benchmarks.offline import offline


def main():
    offline()
    import argparse
    from hashlib import sha256
    import json
    import resource
    from time import process_time, perf_counter
    from tests.test_ranking import matcher, vacancy, signed_snapshot, imported, test_transfer

    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--gaps", action="store_true")
    mode.add_argument("--intelligence", action="store_true")
    mode.add_argument("--market", action="store_true")
    parser.add_argument("count", type=int, choices=[100, 1000, 10000])
    args = parser.parse_args()
    n = args.count
    if args.gaps:
        from apps.analyzer.gaps import summarize
        from tests.test_ranking import CONFIG
    if args.market:
        from apps.analyzer.market import summarize
        from tests.test_ranking import CONFIG, GEO
    if args.intelligence:
        from apps.analyzer.rank_demo import intelligence, overview, encode
        from tests.test_ranking import CONFIG, GEO, PROFILE
    h = test_transfer.Transfer()
    h.setUp()
    try:
        cases = [{}, dict(description="Design industrial drives. PCB required. 4 years."),
                 dict(description="Hardware testing preferred. Training.", country="DE"),
                 dict(description="SiC required. GaN preferred. Mentoring.", salary="EUR 40000 annually"),
                 dict(description="2 years. 5 years. PLECS preferred.",country="GB")]
        for start in range(0,n,1000):
            rows = [vacancy(i,**cases[i%len(cases)]) for i in range(start,min(start+1000,n))]
            db = signed_snapshot(h,rows,1+start//1000)
        pin = sha256(db.read_bytes()).hexdigest()
        engine = matcher()
        begin = perf_counter()
        jobs = imported(db,pin)
        loaded = perf_counter()
        cpu = process_time()
        if args.intelligence:
            report = intelligence(CONFIG, GEO, jobs, PROFILE | {"missing_skills":["PCB","GaN"]}, {})
            report["snapshot_sha256"] = pin
            encode(report)
            overview(report)
            results = report["rankings"]
        elif args.market:
            report = summarize(CONFIG, GEO, jobs, {})
            results = report["evidence"]
        elif args.gaps:
            report = summarize(engine, CONFIG["domains"]["power"], jobs, {}, {"missing_skills":["PCB","GaN"]})
            results = report["vacancies"]
        else:
            results = engine.rank(jobs)
        end = perf_counter()
        elapsed = end-loaded
        cpu = process_time()-cpu
        assert len(results) == n
        name = "intelligence" if args.intelligence else "market" if args.market else "gaps" if args.gaps else "rank"
        print(json.dumps({"jobs":n, "total_s":round(end-begin,4), "read_validate_s":round(loaded-begin,4), name+"_s":round(elapsed,4),
                          name+"_cpu_s":round(cpu,4), "per_second":round(n/elapsed),
                          "process_peak_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}))
    finally:
        h.doCleanups()


if __name__ == "__main__":
    main()
