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
    def test_context_at_screening_boundary(self):
        for phrase,kind,minimum in [
            ("Requires 2 years","minimum",2), ("Exactly 2 years","exact",2),
            ("2 years preferred","preferred",None), ("Does not require 2 years","negated",None),
            ("Requires 2 years of warranty","ambiguous",None),
            ("Requires 2 years or 5 years depending on qualification","conditional",None),
            ("The warranty requires 2 years","ambiguous",None),
            ("For the service agreement, requires 5 years","ambiguous",None),
            ("Requires 5 years, preferably","ambiguous",None),
            ("The warranty requires 5 years","ambiguous",None),
            ("Minimum 5 years of product warranty","ambiguous",None),
            ("Requires 2 years. Requires 5 years","ambiguous",None),
            ("If applying without a degree, the role requires 5 years","conditional",None),
            ("At most 3 years of experience","maximum",0),
            ("Requires 2 years of experience. 5 years preferred","minimum",2),
            ("Requires 2 years of experience and the contract lasts 6 years","minimum",2),
            ("The project lasts 5 years, candidates must have 2 years of experience","minimum",2),
            ("5 years of experience not required","negated",None)]:
            with self.subTest(phrase=phrase):
                row = Discovery().screen(requirement=phrase+".")
                self.assertEqual((row["experience_kind"],row["min_years"]),(kind,minimum))
        self.assertEqual(Discovery().screen(requirement="Requires 5 years of experience."),
                         "experience above limit")

    def test_unrelated_duration_invariance(self):
        for unrelated in ("The warranty requires 5 years","Minimum 7 years of product warranty",
                          "Employment contract duration is 6 years","Our company is 20 years old",
                          "The project requires 5 years","Training lasts exactly 6 years",
                          "The review cycle requires 9 years","We have 30 years of experience"):
            for genuine in ("Requires 2 years","2 years preferred","Exactly 2 years",
                            "Requires 5 years of experience","1–3 years of experience",
                            "2 anni di esperienza","mindestens 5 Jahre Berufserfahrung",
                            "2 ans d’expérience"):
                expected = classify("Engineer",genuine,3)
                for sep in (". ","; "," and "):
                    for left,right in ((genuine,unrelated),(unrelated,genuine)):
                        text = left+sep+right
                        # After a different subject these three abbreviated
                        # fragments no longer establish an experience subject.
                        if (left == unrelated and sep != ". " and genuine in
                                ("Requires 2 years","2 years preferred","Exactly 2 years")):
                            self.assertEqual(classify("Engineer",text,3)[:3],
                                             ("experience unclear",None,None),text)
                        else:
                            self.assertEqual(classify("Engineer",text,3),expected,text)

    def test_independent_thresholds(self):
        for other in ("a 2-year contract", "a 12-month contract",
                      "the contract lasts 1 year", "the contract lasts 12 months",
                      "a six-month project", "training lasts 8 weeks"):
            for n in (2,5):
                claim = f"Requires {n} years of experience"
                for text in (claim, claim+" and "+other, other+" and "+claim):
                    with self.subTest(text=text):
                        status,lo,hi,quote = classify("Junior Engineer",text,3)
                        self.assertEqual((lo,hi,quote),(n,n,claim))
                        result = Discovery().screen(requirement=text+".")
                        self.assertEqual(result if isinstance(result,str) else result["status"],status)
                        self.assertEqual(status,"experience above limit" if n>3 else "check fit")

    def test_title_cannot_resolve_uncertainty(self):
        for text in ("Requires 2 years. Requires 5 years.",
                     "Requires 5 years of experience if applying without a degree",
                     "Requires 18 months of experience", "A 5-year contract",
                     "Requires 2 years of experience or 60 months of experience",
                     "Product warranty: 2 years standard, 5 years required"):
            status,lo,hi,quote = classify("Junior Engineer",text,3)
            self.assertNotIn(status,("check fit","experience above limit"))
            self.assertIsNone(lo)
            self.assertTrue(quote and quote in text)

    def test_coordinated_screening(self):
        for suffix in ("", " and the contract lasts 1 or 2 years",
                       " and training lasts 2 years if needed"):
            self.assertEqual(Discovery().screen(requirement="Requires 5 years of experience"+suffix+"."),
                             "experience above limit")
        for text in ("Product warranty: 2 years standard, 5 years required",
                     "Product warranty: 2 years included, 5 years preferred",
                     "Support: 2 years included; 5 years required",
                     "Maintenance lasts 2 years and requires 5 years",
                     "Service period: 1 year, 2 years preferred, 5 years mandatory"):
            row = Discovery().screen(requirement=text+".")
            self.assertEqual((row["status"],row["min_years"]),("experience unclear",None),text)

    def test_qualifier_scope_invariance(self):
        for unrelated in ("the contract lasts 1 or 2 years","training lasts 2 years if needed",
                          "support: 2 years standard, 5 years required",
                          "term: 2 years included; 5 years preferred",
                          "the project lasts 3 years unless extended",
                          "up to 2 years of training if needed",
                          "service: 2 years included and 5 years not required",
                          "durata progetto: 2 anni, 5 anni richiesti"):
            for genuine in ("Requires 5 years of experience","2 years of experience preferred",
                            "Requires 2 years of experience, 5 years preferred",
                            "2 years of experience not required","2 anni di esperienza",
                            "mindestens 5 Jahre Berufserfahrung","2 ans d’expérience"):
                expected = classify("Engineer",genuine,3)
                for sep in (". ","; ",", "," and ",", while "," und "," e "," et "):
                    for left,right in ((genuine,unrelated),(unrelated,genuine)):
                        text = left+sep+right
                        self.assertEqual(classify("Engineer",text,3),expected,text)

    def test_threshold_interpretation(self):
        from tools.discovery.experience import interpretation
        for text,kind in [("Requires 2 years.","minimum"),("Exactly 2 years","exact"),
                          ("Requires 1–3 years","range"),("2 years preferred","preferred"),
                          ("Requires 2 years. Requires 4 years.","ambiguous"),
                          ("Does not require 2 years","negated"),
                          ("Requires 2 years of warranty","ambiguous")]:
            status,lo,hi,quote = classify("Engineer",text,3)
            self.assertEqual(interpretation(status,quote,lo,hi),kind,text)
        self.assertEqual(classify("Junior Engineer","Requires 7 years.",3)[0],"experience above limit")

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
