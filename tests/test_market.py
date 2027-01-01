"""Offline R3.3 checks using only signed, imported synthetic vacancies."""
import json
from unittest import TestCase
from unittest.mock import patch

from apps.analyzer.market import summarize, readable
from tests.test_gaps import snapshot
from tests.test_ranking import CONFIG, GEO, runtime_dist, test_runtime_dist, vacancy


def market(rows, **filters):
    return summarize(CONFIG, GEO, rows, filters)


def examples():
    jobs = [
        vacancy(1,location="Milano, region: Lombardy",published="2024-11-30",
                salary="EUR 40000 annually gross base",language="English required",
                authorization="Right to work required",sponsorship="No sponsorship",relocation="Relocation required"),
        vacancy(2,location="Milano, region: Lombardy",published="2024-12-01",
                salary="EUR 50000 per year gross base"),
        vacancy(3,country="DE",location="Berlin",salary="EUR 3200 monthly net base",
                description="SiC required. SiC not required. Industrial drives."),
        vacancy(4,country="CH",location="Zürich",salary="CHF 65000-75000 annually gross total",
                title="Food Engineer",description="HACCP required. Dairy."),
        vacancy(5,title="Software Engineer",description="SQL required. Cloud computing.")]


    for job in jobs:
        if job["salary"]:
            job["description"] += " Salary " + job["salary"] + "."
    return jobs


class Market(TestCase):
    def test_compensation_context_and_distant_conditions(self):
        raw = "EUR 42000 annually gross base"
        duty = "Design power converters for industrial drives. " * 12
        cases = [
            (duty+"Salary "+raw+". "+duty, "point"),
            ("Salary "+raw+". "+duty+"Depending on experience.", "conditional"),
            ("Salary "+raw+". "+duty+"EUR 43000 annually.", "contradictory"),
            ("Salary "+raw+". "+duty+"EUR 42000 annually net total.", "contradictory"),
            (duty+"Salary up to "+raw, "upper_bound"),
            (duty+"Salary at least "+raw, "lower_bound"),
            (duty+"Salary "+raw+". "+"Unrecognized. "*40, "ambiguous"),
            (duty, "ambiguous"),
        ]
        rows,_,_ = snapshot(self,[vacancy(i,salary=raw,description=desc)
                                  for i,(desc,_) in enumerate(cases)])
        result = market(rows)
        for i,(desc,kind) in enumerate(cases):
            pay = result["evidence"][f"Demo/{i}"]["compensation"]
            self.assertEqual(pay["description"],desc)
            self.assertEqual(pay["classification"],kind)
            self.assertEqual(pay["included_in_statistics"],kind=="point")
        self.assertEqual(result["compensation"]["usable"]["count"],1)

    def test_compensation_selection_warning(self):
        rows,_,_ = snapshot(self,examples())
        report = market(rows)
        limitations = json.loads(json.dumps(report))["limitations"]
        warning = next(line for line in limitations if "shorter or simpler" in line)
        self.assertIn("may not represent the selected vacancies", warning)
        self.assertIn(warning, readable(report))
        self.assertEqual(report["compensation"]["usable"]["count"], 4)
        self.assertIn("Usable advertised pay: 4 / 5", readable(report))

    def test_comparisons_and_domains(self):
        rows,_,_ = snapshot(self,examples())
        r = market(rows)
        self.assertEqual(r["sample_size"],5)
        self.assertEqual(r["dimensions"]["region"]["groups"]["lombardy"]["count"],2)
        self.assertEqual(r["dimensions"]["domain"]["groups"]["food"]["refs"],["Demo/4"])
        self.assertEqual(r["dimensions"]["employer"]["groups"]["synthetic workshop"]["count"],5)
        self.assertEqual(r["compensation"]["usable"]["percent"],80)
        for group,key in (("country","IT"),("industry","industrial drives")):
            for field in ("language","authorization","sponsorship","relocation"):
                item = r["dimensions"][group]["groups"][key]["conditions"][field]
                self.assertEqual(next(iter(item["groups"].values()))["refs"],["Demo/1"])
        sic = r["skills"]["groups"]["sic"]
        self.assertEqual(sic["refs"],["Demo/1","Demo/2"])
        pay, = sic["compensation"]["groups"]
        self.assertEqual((pay["minimum"],pay["median"],pay["maximum"]),(40000,45000,50000))
        self.assertTrue(pay["small_sample"])
        self.assertIn("Historical sample",readable(r))
        self.assertEqual(r, market(rows[::-1]))

    def test_incompatible_pay_and_uncertainty(self):
        values = ["EUR 40000 annually gross base","GBP 40000 annually gross base",
                  "EUR 40000 annually net base","EUR 40000 monthly gross base",
                  "EUR 40000 annually gross total","EUR 40000 annually",
                  "EUR 35000-45000 annually gross base","EUR 50000-30000 annually",
                  "EUR 40000 annually or EUR 70000 annually","negotiable",None]
        rows,_,_ = snapshot(self,[vacancy(i,salary=s,description=s or "No details") for i,s in enumerate(values)] + [
            vacancy(50,salary=values[0],description="Salary EUR 90000 annually gross base.")])
        pay = market(rows)["compensation"]
        self.assertEqual(len(pay["groups"]),7)
        self.assertEqual(pay["missing"]["count"],1)
        self.assertEqual(pay["unresolved"]["count"],4)
        band, = [g for g in pay["groups"] if g["kind"]=="range"]
        self.assertNotIn("median",band)
        self.assertEqual(band["median_minimum"],35000)
        self.assertEqual(band["median_maximum"],45000)

    def test_presentation_invariance(self):
        cases = [
            ("EUR 50000 annually","Salary EUR 50000 annually gross base","point","gross","base"),
            ("EUR 80000 annually","Salary EUR 80000 annually net total","point","net","total"),
            ("EUR 60000 annually","Salary EUR 60000 annually variable depending on performance","conditional",None,None),
            ("EUR 90000 annually","Up to EUR 90000 annually","upper_bound","unspecified","unspecified"),
            ("EUR 70000 annually","Salary EUR 70000 annually or 80000 annually depending on experience","conditional",None,None),
            ("EUR 42000 annually","Stipendio fino a EUR 42000 annually","upper_bound","unspecified","unspecified"),
            ("EUR 42000 annually","Gehalt mindestens EUR 42000 annually","lower_bound","unspecified","unspecified"),
            ("EUR 42000 annually","Salaire jusqu’à EUR 42000 annually","upper_bound","unspecified","unspecified"),
            ("CHF 5500 monthly","Net total CHF 5500 monthly","point","net","total"),
            ("GBP 30-45 hourly","GBP 30-45 hourly gross base","range","gross","base"),
            ("EUR 42000 annually","EUR 42000 annually maximum","upper_bound","unspecified","unspecified"),
            ("EUR 42000 annually","EUR 42000 annually selon expérience","conditional",None,None),
        ]
        variants = [" ", "   ", "\t", "\n", "\r\n", "\n\n", "\n• ", " ▪ ", "\n* "]
        jobs = []
        expected = {}
        for raw, text, kind, tax, basis in cases:
            for sep in variants:
                for body in (text.replace(" ",sep),text.rsplit(" ",1)[0]+sep+text.rsplit(" ",1)[1]):
                    ref = f"Demo/{len(jobs)}"
                    jobs.append(vacancy(len(jobs),salary=raw,description=body))
                    expected[ref] = (kind,tax,basis,kind in ("point","range"))
        rows,_,_ = snapshot(self,jobs)
        result = market(rows)
        self.assertEqual(len(result["evidence"]),len(jobs))
        for ref, item in result["evidence"].items():
            c = item["compensation"]
            with self.subTest(ref=ref, excerpts=c["excerpts"]):
                self.assertEqual((c["classification"],c.get("tax"),c.get("basis"),
                                  c["included_in_statistics"]),expected[ref])
        for group in result["compensation"]["groups"]:
            self.assertEqual(group["count"],18)
            self.assertTrue(all(expected[ref][3] for ref in group["refs"]))

    def test_multiline_provenance_and_statistics(self):
        jobs = []
        for amount, qualifier in [(50000,"gross base"),(80000,"net total"),
                                  (60000,"variable depending on performance")]:
            raw = f"EUR {amount} annually"
            jobs.append(vacancy(amount,salary=raw,description="Salary "+raw+"\r\n"+qualifier))
        rows,_,_ = snapshot(self,jobs)
        r = market(rows)
        self.assertEqual(r["evidence"]["Demo/50000"]["compensation"]["excerpts"],[jobs[0]["description"]])
        for pay in (r["compensation"],r["dimensions"]["country"]["groups"]["IT"]["compensation"]):
            self.assertEqual([(g["tax"],g["basis"],g["median"]) for g in pay["groups"]],
                             [("gross","base",50000),("net","total",80000)])
            self.assertEqual(pay["unresolved"]["refs"],["Demo/60000"])

    def test_statement_boundaries(self):
        jobs = []
        raw = "EUR 42000 annually"
        for sep in ("\n","\r\n","\n\n","\n• ","; ",". "):
            for unrelated in ("Up to 5 years experience", "Net zero by 2030", "Variable frequency drives",
                              "Travel up to 20%", "Team of 40000 employees"):
                jobs.append(vacancy(len(jobs),salary=raw,description=unrelated+sep+raw+sep+unrelated))
            for other in ("EUR 42000 annually net total", "EUR 42000 monthly", "CHF 42000 annually"):
                jobs.append(vacancy(len(jobs),salary=raw,description=raw+" gross base"+sep+other))
        rows,_,_ = snapshot(self,jobs)
        pay = market(rows)["compensation"]
        self.assertEqual(pay["classifications"]["contradictory"]["count"],18)
        self.assertEqual(pay["usable"]["count"],30)
        self.assertEqual(pay["groups"][0]["tax"],"unspecified")

    def test_bounds_and_alternatives(self):
        rows,_,_ = snapshot(self,[
            vacancy(1,salary="EUR 90000 annually",description="Up to EUR 90,000 annually."),
            vacancy(2,salary="EUR 70000 annually",description="Salary EUR 70000 annually or 80000 annually depending on experience."),
            vacancy(3,salary="Starting at EUR 55000 annually gross base"),
            vacancy(4,salary="EUR 60000 annually",description="Salary EUR 60000 annually; or 75000."),
            vacancy(5,salary="EUR 45000 annually",description="SiC required. Salary EUR 45000 annually.")])
        r = market(rows)
        evidence = [r["evidence"][f"Demo/{i}"]["compensation"] for i in range(1,6)]
        self.assertEqual([e["classification"] for e in evidence],
                         ["upper_bound","conditional","lower_bound","conditional","point"])
        self.assertEqual(evidence[0]["maximum"],90000)
        self.assertIsNone(evidence[0]["minimum"])
        self.assertEqual(evidence[2]["minimum"],55000)
        self.assertIsNone(evidence[2]["maximum"])
        self.assertEqual(evidence[2]["basis"],"base")
        self.assertTrue(evidence[1]["excerpts"])
        for pay in (r["compensation"],r["dimensions"]["country"]["groups"]["IT"]["compensation"],
                    r["skills"]["groups"]["sic"]["compensation"]):
            group, = pay["groups"]
            self.assertEqual(group["refs"],["Demo/5"])
            self.assertEqual(group["median"],45000)
        self.assertEqual(sum(v["count"] for v in r["compensation"]["classifications"].values()),5)

    def test_qualifier_insertions(self):
        templates = ["Up to {}", "At least {}", "Maximum {}", "From {}", "Fino a {}",
                     "Bis zu {}", "Jusqu’à {}", "Mindestens {}", "A partire da {}",
                     "{} depending on experience", "{} subject to approval", "{} or 85000",
                     "{} plus 10% bonus", "{} including allowances", "{} variable",
                     "{} je nach Erfahrung", "{} selon expérience", "{} in base a esperienza",
                     "Approximately {}", "{} negotiable", "{} + commission", "{} or EUR 85000",
                     "{} (estimated)", "{}; depending on experience", "Estimated offer: {}"]
        jobs = []
        for amount in ("EUR 70000 annually", "CHF 6000 monthly net base"):
            for template in templates:
                qualified = template.format(amount)
                for field, body in ((amount,qualified),(qualified,amount)):
                    jobs.append(vacancy(len(jobs),salary=field,description="Salary "+body+"."))
        rows,_,_ = snapshot(self,jobs)
        # Importer quarantine is independent of parsing. Test every accepted pair.
        self.assertEqual(len(rows),len(jobs))
        result = market(rows)
        self.assertEqual(result["compensation"]["groups"],[])
        for proof in result["evidence"].values():
            self.assertNotEqual(proof["compensation"]["classification"],"point")

    def test_unrelated_numbers_and_qualifiers(self):
        amount = "EUR 48000 annually gross base"
        jobs = []
        for other in ("Up to 15% travel","At least 3 years required","Team of 70000 employees",
                      "Remote work depending on location","Variable frequency drives",
                      "If available, start in 2026","Net zero by 2030","Minimum 2 office days"):
            for text in (other+". Salary "+amount, "Salary "+amount+". "+other, other):
                jobs.append(vacancy(len(jobs),salary=amount,description=text+"."))
        rows,_,_ = snapshot(self,jobs)
        group, = market(rows)["compensation"]["groups"]
        self.assertEqual((group["count"],group["median"]),(16,48000))
        self.assertEqual(market(rows)["compensation"]["unresolved"]["count"],8)

    def test_qualifiers_without_repeated_currency(self):
        rows,_,_ = snapshot(self,[vacancy(i,salary="EUR 90000 annually",description=s)
                                  for i,s in enumerate(("Up to 90000.", "EUR 90000 annually. Depending on qualifications.",
                                                        "Salary EUR 90000 annually; alternatively 85000.",
                                                        "EUR 90000 annually; maximum 90,000."))])
        self.assertEqual(market(rows)["compensation"]["unresolved"]["count"],4)

    def test_conflicting_pay_dimensions(self):
        raw = "EUR 50000 annually gross base"
        others = ["EUR 50000 annually net base", "EUR 50000 annually gross total",
                  "GBP 50000 annually gross base", "EUR 50000 monthly gross base",
                  "EUR 51000 annually gross base","EUR 50000-70000 annually gross base"]
        rows,_,_ = snapshot(self,[vacancy(i,salary=raw,description="Industrial drives. Salary "+s+".")
                                  for i,s in enumerate(others)])
        result = market(rows)
        self.assertEqual(result["compensation"]["classifications"]["contradictory"]["count"],len(others))
        self.assertFalse(result["dimensions"]["industry"]["groups"]["industrial drives"]["compensation"]["groups"])

    def test_history_and_duplicate_conflicts(self):
        a,b = examples()[:2]
        rows,_,_ = snapshot(self,[a,a|dict(req="6",retrieved="2025-03-01T00:00:00Z"),
                                  b,b|dict(req="7",salary="EUR 99999 annually"),vacancy(8)])
        r = market(rows)
        self.assertEqual(r["sample_size"],2)
        self.assertEqual(r["conflicting_listings"],1)
        self.assertEqual(r["compensation"]["usable"]["count"],1)
        self.assertEqual(list(r["publication_month"]["groups"]),["2024-11"])
        self.assertEqual(r["publication_month"]["missing_or_unresolved"]["count"],1)
        self.assertEqual(list(r["collection_month"]["groups"]),["2025-01"])
        self.assertEqual(r["collection_month"]["missing_or_unresolved"]["count"],1)
        self.assertEqual(r,market(rows[::-1]))

    def test_conflicting_conditions(self):
        rows,_,_ = snapshot(self,[vacancy(relocation="Relocation required",
                                           description="Relocation not required.",
                                           language="English required or no language requirement")])
        conditions = market(rows)["dimensions"]["country"]["groups"]["IT"]["conditions"]
        for field in ("relocation","language","authorization","sponsorship"):
            self.assertEqual(conditions[field]["groups"],{})
            self.assertEqual(conditions[field]["missing_or_unresolved"]["count"],1)

    def test_filters(self):
        rows,_,_ = snapshot(self,examples())
        before = market(rows)
        filtered = market(rows,domain=["power"],country=["IT"],region=["Lombardy"],
                          experience=["early"],industry=["industrial drives"],
                          role=["Power Electronics Engineer"],employer=["Synthetic Workshop"])
        self.assertEqual(filtered["sample_size"],2)
        self.assertEqual(market(rows,domain=["computing"])["sample_size"],1)
        empty = market(rows,country=["BE"])
        self.assertIsNone(empty["compensation"]["usable"]["percent"])
        self.assertEqual(empty["collection_month"]["groups"],{})
        self.assertEqual(market(rows),before)
        for bad in ({"domain":["bad"]},{"country":"IT"},{"live":True}):
            with self.assertRaises(ValueError):
                market(rows,**bad)

    def test_isolated_market(self):
        rows,raw,pin = snapshot(self,examples())
        d = test_runtime_dist.Distributions()
        d.setUp()
        self.addCleanup(d.doCleanups)
        old = runtime_dist.project
        def provision(name,data):
            if name == "config/domains.json":
                return json.dumps(CONFIG | {"snapshot_sha256":pin}).encode()
            return old(name,data)
        with patch.object(runtime_dist,"project",provision):
            root = d.package("analyzer")
        slot = root/".job-private/components/analyzer"
        slot.mkdir(parents=True)
        (slot/"market_filters.json").write_text('{"domain":["power"]}')
        code = "sys.argv=['demo','--market-demo']; runpy.run_module('apps.analyzer',run_name='__main__')"
        (slot/"imported.sqlite").write_bytes(raw+b"x")
        d.child(root,code,1)
        target = slot/"market.json"
        self.assertFalse(target.exists())
        (slot/"imported.sqlite").write_bytes(raw)
        self.assertIn(b"Historical sample: 3", d.child(root,code))
        self.assertEqual(json.loads(target.read_bytes()),market(rows,domain=["power"]))
        self.assertEqual(target.stat().st_mode & 0o777, 0o600)
        d.child(root,code,1)

    def test_complete_field_boundaries(self):
        raw = "EUR 90000 annually"
        cases = []
        for n in (15, 16, 17):
            cases.append(("SiC required\n"*(n-1)+raw, n <= 16, "description_fragment_limit"))
        for n in (255, 256, 257):
            left, right = "SiC required. "*15+"Team of ", " employees. "+raw
            text = left+"1"*(n-len(left+right))+right
            self.assertEqual(len(text), n)
            cases.append((text, n <= 256, "description_character_limit"))
        rows,_,_ = snapshot(self,[vacancy(i, salary=raw, description=text)
                                  for i,(text,_,_) in enumerate(cases)])
        result = market(rows)
        self.assertEqual(result["compensation"]["usable"]["count"],4)
        for i,(text,ok,reason) in enumerate(cases):
            pay = result["evidence"][f"Demo/{i}"]["compensation"]
            self.assertEqual(pay["description"],text)
            self.assertEqual(pay["classification"],"point" if ok else "ambiguous")
            self.assertEqual(pay["manual_review"],[] if ok else [reason])

    def test_whitespace_is_not_evidence(self):
        raw = "EUR 90000 annually"
        jobs = [vacancy(i,salary=raw,description="Up\n"+" \t\n"*n+"to\n"+raw)
                for i,n in enumerate((14,15,16,17,1000))]
        rows,_,_ = snapshot(self,jobs)
        for record in market(rows)["evidence"].values():
            pay = record["compensation"]
            self.assertEqual(pay["classification"],"upper_bound")
            self.assertFalse(pay["included_in_statistics"])

    def test_incomplete_processing_never_confirms_pay(self):
        from apps.analyzer.market import salary
        raw = "EUR 90000 annually"
        for filler in ("SiC required\n"*17, "SiC required. "*20, "SiC required.\n"*22):
            for qualifier in ("up to","minimum","if approved","or 80000","EUR 70000 monthly",""):
                for text in (qualifier+"\n"+filler+raw, raw+"\n"+filler+qualifier):
                    for structured,description in ((raw,text),(text,raw),(text,text)):
                        pay,value = salary(dict(salary=structured,description=description))
                        self.assertEqual(pay["classification"],"ambiguous")
                        self.assertTrue(pay["manual_review"])
                        self.assertFalse(pay["included_in_statistics"])
                        self.assertIsNone(value)
                        self.assertEqual((pay["structured"],pay["description"]),(structured,description))

    def test_positive_corroboration_required(self):
        raw = "EUR 90000 annually"
        jobs = [vacancy(i,salary=raw,description=text) for i,text in enumerate((
            "SiC required.",raw+"?",raw+"\npending confirmation","Subject to review. "+raw,
            "Travel up to 10%. "+raw))]
        rows,_,_ = snapshot(self,jobs)
        result = market(rows)
        for i in range(5):
            pay = result["evidence"][f"Demo/{i}"]["compensation"]
            self.assertEqual(pay["included_in_statistics"], i == 4)
