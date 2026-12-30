"""Run via unittest discover -s benchmarks. Never install with an application."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

import offline
from worker import record


class BenchmarkTests(unittest.TestCase):
    def test_deterministic_inputs(self):
        for size in offline.SIZES:
            ids = [record(i)["identifier"]["value"] for i in range(size)]
            self.assertEqual(len(set(ids)), size * 9 // 10)
            self.assertEqual(record(size-1), record(size-2))
        sample = [record(i) for i in range(100)]
        bodies = [job["description"] for job in sample]
        self.assertGreater(max(map(len, bodies)), 5 * min(map(len, bodies)))
        for text in ("Salary EUR", "years of experience", "IGBT", "GaN"):
            self.assertTrue(any(text in body for body in bodies))
            self.assertTrue(any(text not in body for body in bodies))
        self.assertEqual({"validThrough" in job for job in sample}, {False, True})

    def test_summary(self):
        result = offline.summarize([{"wall_s": n} for n in (1, 2, 3, 4, 5)])
        self.assertEqual(result["wall_s"]["median"], 3)
        self.assertEqual(result["wall_s"]["max"], 5)
        self.assertAlmostEqual(result["wall_s"]["sd"], 2.5**0.5)

    def test_closed_workloads(self):
        for stage, count in (("live",100), ("collect",101), ("-c",100)):
            with self.assertRaises(ValueError):
                offline.worker(stage, count, Path.cwd())

    def test_inherited_filter_and_smoke_pipeline(self):
        # Deny socket creation before any connect, address resolution or traffic.
        code = """
import sys, tempfile, subprocess, json, os
from pathlib import Path
sys.path.insert(0,str(Path.cwd()/"benchmarks"))
import offline
offline.offline()
probe = '''import socket, errno
for family in (socket.AF_INET, socket.AF_INET6):
    try:
        socket.socket(family, socket.SOCK_STREAM)
    except PermissionError as exc:
        assert exc.errno == errno.EPERM
    else:
        raise SystemExit(1)
'''
subprocess.run([sys.executable,'-I','-S','-B','-c',probe],env={},check=True)
sys.path.insert(0,str(Path.cwd()))
from apps.runtime import checked
base = checked(Path.cwd()/'.job-private/tmp')
os.umask(0o077)
base.mkdir(mode=0o700,parents=True,exist_ok=True)
assert base.stat().st_uid == os.getuid() and base.stat().st_mode & 0o077 == 0
with tempfile.TemporaryDirectory(dir=base) as tmp:
    samples = {s:offline.worker(s,100,Path(tmp)) for s in ('prepare', *offline.STAGES)}
    print(json.dumps(samples))
"""
        rows = json.loads(subprocess.check_output(
            [sys.executable, "-I", "-S", "-B", "-c", code], cwd=offline.ROOT, env={}, timeout=60))
        self.assertEqual(rows["import"]["accepted"], 90)
        self.assertEqual(rows["import"]["batches"], 1)
        self.assertEqual(rows["validate"]["bytes"], rows["export"]["bytes"])
        for stage in offline.STAGES:
            for field in ("wall_s", "cpu_s", "peak_KiB", "startup_s", "units_s", "bytes"):
                self.assertGreater(rows[stage][field], 0)
