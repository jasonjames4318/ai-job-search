"""Isolated package smoke tests, not OS isolation tests."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from apps import runtime

ROOT = Path(__file__).resolve().parents[1]
FLAGS = {"collector": "--offline", "analyzer": "--demo"}
BOOT = """
import sys, runpy
sys.path.insert(0, sys.argv.pop(1))
role = sys.argv.pop(1)
def deny(event, args):
    if event.startswith(('socket.', 'subprocess.', 'os.system')):
        raise SystemExit(90)
    # pathlib imports urllib.parse for file URI handling.
    if event == 'import' and role == 'analyzer' and args[0] not in ('urllib', 'urllib.parse') and args[0].split('.')[0] in (
        'tools','socket','ssl','http','urllib','subprocess'):
        raise SystemExit(91)
sys.addaudithook(deny)
runpy.run_module('apps.' + role, run_name='__main__')
"""


def minimal(root, role):
    files = ['apps/__init__.py', 'apps/runtime.py', 'config/' + role + '.json']
    files += [str(p.relative_to(ROOT)) for p in (ROOT / 'apps' / role).glob('*.py')]
    if role == 'collector':
        files += ['config/search/international.json']
        files += ['tools/' + name + '.py' for name in
                  ('discover_jobs', 'posting_guard', 'page_decode', 'robots_check', 'job_key', 'rank_state')]
        files += [str(p.relative_to(ROOT)) for p in (ROOT / 'tools/discovery').glob('*.py')]
    for file in files:
        dest = root / file
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / file, dest)


def invoke(root, role, *args):
    env = {k: os.environ[k] for k in ('SystemRoot','WINDIR') if k in os.environ}
    return subprocess.run([sys.executable, '-I', '-S', '-B', '-c', BOOT,
                           str(root), role, FLAGS[role], *args],
                          cwd=root, env=env, capture_output=True, text=True, timeout=15)


class Boundaries(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        override = patch.object(runtime, 'ROOT', self.root)
        override.start()
        self.addCleanup(override.stop)

    def test_reserved_roots(self):
        a = runtime.storage('analyzer', 'analyzer')
        c = runtime.storage('collector', 'collector')
        self.assertFalse(a.is_relative_to(c) or c.is_relative_to(a))
        for name in ('', '.', '..', './collector', '../analyzer', 'analyzer',
                     'collector/../analyzer', 'analyzer/data', 'collector/private',
                     'ANALYZER', r'..\analyzer', str(a), str(c)):
            with self.subTest(name=name), self.assertRaises(ValueError):
                runtime.storage('collector', name)

    def test_relative_and_parent_components(self):
        for path in (Path('relative'), self.root / '..' / 'escape'):
            with self.assertRaises(ValueError):
                runtime.checked(path)

    def test_symlink_alias_and_ancestor(self):
        a = runtime.storage('analyzer','analyzer')
        c = runtime.storage('collector','collector')
        a.mkdir(parents=True)
        try:
            c.symlink_to(a, target_is_directory=True)
        except OSError as exc:
            self.skipTest(str(exc))
        with self.assertRaises(ValueError):
            runtime.storage('collector','collector')
        with self.assertRaises(ValueError):
            runtime.checked(c / 'nested')
        with self.assertRaises(ValueError):
            runtime.read_config(c / 'config.json')

    def test_minimal_packages(self):
        for role, other in [('analyzer','collector'), ('collector','analyzer')]:
            with self.subTest(role=role):
                target = self.root / role
                minimal(target,role)
                self.assertFalse((target/'apps'/other).exists())
                self.assertFalse((target/'config'/(other+'.json')).exists())
                self.assertEqual((target/'tools').exists(),role=='collector')
                result = invoke(target,role)
                self.assertEqual(result.returncode,0,result.stderr)
                data = json.loads(result.stdout)
                self.assertTrue(data['synthetic'])
                self.assertEqual(data.get('project_count',data.get('records')),2 if role=='analyzer' else 1)
                self.assertEqual(result.stdout, invoke(target,role).stdout)
                base = target/'.job-private/components'
                self.assertEqual(list(base.iterdir()),[base/role])
                self.assertEqual(list((base/role).iterdir()),[])
                self.assertEqual(invoke(target,role,'--live').returncode,2)
                self.assertEqual(invoke(target,role,'--import','payload').returncode,2)

    def test_fail_closed(self):
        for role in FLAGS:
            target=self.root/role
            minimal(target,role)
            path=target/'config'/(role+'.json')
            config=json.loads(path.read_text())
            config['storage']='../other'
            for bad in (json.dumps(config),'{"a":1,"a":2}', '{',' '*65537):
                path.write_text(bad)
                result=invoke(target,role)
                self.assertEqual(result.returncode,2,result.stderr)
                self.assertFalse(result.stdout)
            self.assertFalse((target/'.job-private').exists())
            path.unlink()
            self.assertEqual(invoke(target,role).returncode,2)
