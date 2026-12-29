import json
from datetime import date
from pathlib import Path
import unittest
from tools.discovery.filtering import evaluate, identity
from tools.discovery.sources import links
from tools.discovery.web import validate


class Discovery(unittest.TestCase):
    cfg=json.loads((Path(__file__).parents[1]/'config/search/international.json').read_text())

    def screen(self, posted='2026-03-01', requirement='with 2 years of experience'):
        return evaluate(dict(title='Power Electronics Engineer',company='Example',location='Milano',
                             country='IT',posted=posted,url='https://example.invalid/job',
                             description=requirement+' Design gate drivers for SiC MOSFET power converters.'*5),
                        self.cfg,{'IT':self.cfg['groups'][0]},date(2026,3,30))

    def test_calendar_window(self):
        self.assertEqual(self.screen('2026-02-28'),'outside date window')
        self.assertEqual(self.screen('2026-03-31'),'outside date window')
        self.assertEqual(self.screen(None)['status'],'undated')

    def test_experience(self):
        self.assertEqual(self.screen(requirement='at least 5 years'),'experience above limit')
        self.assertEqual(self.screen(requirement='with 3-5 years')['status'],'borderline')
        self.assertEqual(self.screen()['status'],'check fit')

    def test_priority_and_identity(self):
        self.assertEqual(len({c for g in self.cfg['groups'] for c in g['countries']}),14)
        row=self.screen()
        self.assertTrue(row['lombardy'] and row['highlight'])
        self.assertIsNone(row['authorization'])
        self.assertEqual(identity(row),identity(dict(row,company='Example Ltd')))

    def test_origins(self):
        self.assertEqual(links('<a href="https://other.invalid/job">','https://example.invalid/','job'),[])
        with self.assertRaises(ValueError):
            validate('https://other.invalid/','example.invalid')


from tempfile import TemporaryDirectory
from unittest.mock import patch
from tools import discover_jobs
from tools.discovery.experience import classify
from tools.discovery.filtering import safe_url
from tools.discovery.verification import canonical, employer, reconcile
from tools.discovery.web import Public
from tools.discovery.report import plain


class Evidence(unittest.TestCase):
    def test_requirements(self):
        for text, expected in [
            ('esperienza2 anni', ('check fit', 2, 2)),
            ('mindestens 3 Jahre Berufserfahrung', ('check fit', 3, 3)),
            ('1–2 years of experience', ('check fit', 1, 2)),
            ('3 to 5 years of experience', ('borderline', 3, 5)),
            ('minst 5 års erfarenhet', ('experience above limit', 5, 5)),
            ('more than 3 years of experience', ('experience above limit', 4, 4)),
            ('5 years of experience preferred', ('preferred only', None, None)),
            ('we have 30 years of experience', ('experience unclear', None, None)),
            ('2 years of experience or 5 years of experience', ('multiple thresholds',None,None)),
        ]:
            with self.subTest(text=text):
                self.assertEqual(classify('Engineer',text,3)[:3],expected)

    def test_seniority_overrides_title(self):
        self.assertEqual(classify('Junior engineer','minimum 6 years',3)[0],'experience above limit')

    def test_missing_and_closed(self):
        self.assertEqual(Discovery().screen(requirement='position has been filled'),'closed')

    def test_canonical(self):
        self.assertEqual(canonical('https://x.example/j?id=7&utm_medium=a#x'),
                         canonical('https://x.example/j?id=7'))
        self.assertNotEqual(canonical('https://x.example/j?id=8'),canonical('https://x.example/j?id=7'))

    def test_employer_scope(self):
        src=dict(kind='employer',employer_names=['Example'],url='https://careers.example/jobs')
        j=dict(company='Example',req='42',url='https://careers.example/jobs/42')
        self.assertTrue(employer(j,src))
        for change in [dict(req=None),dict(company='Other'),dict(url='https://board.example/42')]:
            self.assertFalse(employer(dict(j,**change),src))

    def test_duplicated_and_distinct(self):
        row=Discovery().screen()
        row.update(direct=False,req='1')
        second=dict(row,listing=row['listing']+'/2',req='2')
        copy=dict(row,direct=True,listing=row['listing']+'?utm_source=abc')
        rejected=[]
        records=reconcile([row,copy,second],{},rejected,date.today(),30)
        self.assertEqual(len(records),2)
        self.assertTrue(records[0]['direct'])
        self.assertEqual(rejected[0]['reason'],'duplicate')

    def test_uncertain_duplicates_survive(self):
        row=dict(Discovery().screen(),direct=False)
        second=dict(row,listing=row['listing']+'/2',fingerprint='other')
        records=reconcile([row,second],{},[],date.today(),30)
        self.assertEqual(len(records),2)
        self.assertTrue(all(r['possible_duplicate'] for r in records))

    def test_stale_employer_beats_repost(self):
        url='https://careers.example/job/123'
        row=dict(Discovery().screen(),direct=False,application=url+'/apply')
        ref=dict(title=row['title'],country='IT',url=url,req='123',posted='2026-01-01')
        rejected=[]
        self.assertFalse(reconcile([row],{canonical(url):ref},rejected,date(2026,3,30),30))
        self.assertEqual(rejected[0]['employer_date'],'2026-01-01')

    def test_unsafe_routes(self):
        self.assertFalse(safe_url('https://user@evil.example/'))
        self.assertFalse(safe_url('https://test.example/x)[bad](url)'))
        self.assertNotIn('[click]',plain('[click](url)'))
        with self.assertRaises(ValueError):
            Public('host.example').get('https://host.example/%61pply/1')

    def test_robots_denial(self):
        w=Public('host.example')
        w.policy='User-agent: *\nDisallow: /jobs'
        with patch('tools.discovery.web.validate',return_value='/jobs'), patch.object(w,'raw') as raw:
            with self.assertRaises(ValueError):
                w.get('https://host.example/jobs')
            raw.assert_not_called()

    def test_offline_cli(self):
        import csv
        import os
        with TemporaryDirectory() as tmp:
            previous=Path.cwd()
            self.addCleanup(os.chdir,previous)
            os.chdir(tmp)
            root=Path('archive')
            (root/'dis').mkdir(parents=True)
            (root/'detaildata').mkdir()
            url='https://careers.example/jobs/77'
            src=dict(url='https://careers.example/index',kind='employer',countries=['IT'],employer_names=['Example'])
            cfg=dict(Discovery.cfg,sources={'Example':src})
            Path('config.json').write_text(json.dumps(cfg))
            (root/'dis/Example').write_text('<loc>'+url+'</loc>')
            j={'@type':'JobPosting','identifier':{'value':'77'},'datePosted':'2026-03-20',
               'title':'Junior Power Electronics Engineer','hiringOrganization':{'name':'Example'},
               'description':'Design DC/DC converters and gate drivers in a laboratory. '*5,
               'jobLocation':{'address':{'addressCountry':'IT','addressLocality':'Milano'}}}
            (root/'detaildata/77').write_text(url+'\n<script type="application/ld+json">'+json.dumps(j)+'</script>')
            args=['discover','--config','config.json','--priority','1','--region','Lombardy','--as-of','2026-03-30']
            with patch.object(discover_jobs,'CACHE',root),patch('sys.argv',args),patch.object(Public,'get') as get:
                discover_jobs.main()
                get.assert_not_called()
            out=Path('reports/discovery')
            rows=json.loads((out/'jobs.json').read_text())
            self.assertEqual(rows[0]['verification'],'employer record')
            with (out/'jobs.csv').open(encoding='utf-8-sig') as f:
                self.assertEqual(next(csv.DictReader(f))['id'],rows[0]['id'])
            self.assertFalse((out/'search-state.json').exists())
            os.chdir(previous)
