"""Offline R4.2 list views over signed synthetic samples."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from apps.analyzer.dashboard import opportunities, render, settings
from apps.transfer.contracts import encode
from tests.test_intelligence import report, snapshot
from tests.test_ranking import CONFIG, GEO, PROFILE, runtime_dist, test_runtime_dist, vacancy


class Views(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        rows, self.raw, self.pin = snapshot(self, [
            vacancy(1,location="Milano, region: Lombardy",published="2024-12-28",
                    description="Industrial drives. PCB required. Requires 2 years. Salary EUR 50000 annually.",
                    salary="EUR 50000 annually",authorization="Right to work required",sponsorship="No sponsorship"),
            vacancy(2,country="DE",published="2024-12-01",sponsorship="Under review",
                    description="SiC required."),
            vacancy(3,country="DE",title='Power Electronics Engineer & "https://example.invalid"'),
            vacancy(4,country="GB",published="2024-12-01"),
            vacancy(5,title="Food Engineer",description="HACCP required."),
            vacancy(6,title="Software Engineer",description="SQL required."),
            vacancy(7,sponsorship="No sponsorship",description="Sponsorship available.")])
        self.assertNotIn("7",[job["req"] for job in rows])
        self.rows = rows
        self.data = report(rows) | dict(snapshot_sha256=self.pin)

    def options(self, **changes):
        path = self.base/"dashboard.json"
        path.write_text(json.dumps(dict(profile=1,domain="power") | changes))
        return settings(self.base,CONFIG,GEO)[1]

    def test_explicit_cities_and_list_preferences(self):
        original = encode(self.data)
        opts = self.options(filters=dict(city=[" MILANO "]))
        self.assertEqual([j["req"] for j in opportunities(self.data,opts)],["1"])
        html = render(self.data,opts)
        self.assertIn(b"City: Milano",html)
        self.assertIn(b"Advertised pay: EUR 50000 annually",html)
        self.assertIn(b"Showing 1 of 4",html)
        self.assertIn(b"Source: <code>",html)
        self.assertNotIn(b'href="https:',html)
        opts = self.options(filters=dict(prefer=["country:gb","city:milano"]))
        self.assertEqual([j["req"] for j in opportunities(self.data,opts)][:2],["4","1"])
        self.assertEqual(encode(self.data),original)
        with self.assertRaises(ValueError):
            self.options(filters=dict(prefer=["country:XX"]))
        opts = self.options(filters=dict(city=["unknown"]))
        self.assertEqual(len(opportunities(self.data,opts)),3)
        item = self.data["market"]["evidence"]["Demo/1"]
        item["application"] = "<img src=x>"
        self.assertIn(b"&lt;img src=x&gt;",render(self.data))

    def test_intersection_and_denominators(self):
        original = encode(self.data)
        filters = dict(country=["IT","DE"],region=["Lombardy"],role=["Power Electronics Engineer"],
                       industry=["Industrial drives"],experience=["early"],min_score=1,min_coverage=1,
                       compensation=["usable"],as_of="2025-01-01",max_days=4,
                       work_authorization=["confirmed"],authorization=["Right to work required"],
                       sponsorship=["No sponsorship"])
        opts = self.options(filters=filters)
        self.assertEqual([j["req"] for j in opportunities(self.data,opts)],["1"])
        html = render(self.data,opts)
        self.assertIn(b"Showing 1 of 4",html)
        self.assertIn(b"Usable: 1 / 4",html)
        self.assertIn(b"Eligibility unknown",html)
        self.assertIn(b"may not represent",html)
        for key,value in (("max_days",3),("min_score",100),("min_coverage",100),("country",["GB"])):
            empty = self.options(filters=filters | {key:value})
            self.assertIn(b"Showing 0 of 4",render(self.data,empty))
        self.assertEqual(original,encode(self.data))

    def test_unknowns_and_ties(self):
        for direction,order in [("asc","2413"),("desc","1243")]:
            opts = self.options(sort="published",direction=direction)
            self.assertEqual("".join(j["req"] for j in opportunities(self.data,opts)),order)
        opts = self.options(filters={"publication":["unknown"],"region":["unknown"]})
        self.assertEqual([j["req"] for j in opportunities(self.data,opts)],["3"])
        self.assertIn(b"&amp; &quot;https://example.invalid&quot;",render(self.data,opts))
        opts = self.options(filters={"sponsorship":["unknown"],"country":["DE"]},sort="region")
        self.assertEqual([j["req"] for j in opportunities(self.data,opts)],["2","3"])
        self.assertEqual(render(self.data,opts),render(self.data,opts))

    def test_region_filter_and_sort_share_unknown_group(self):
        locations = ["region: Lombardy", "region: Unknown", "region: Zurich", "Milano",
                     "region:   uNkNoWn  ", "region: Unknown Valley"]
        rows,_,_ = snapshot(self,[vacancy(i,location=loc) for i,loc in enumerate(locations)])
        data = report(rows)
        for direction, order in (("asc","052134"), ("desc","250134")):
            for sample in (data, dict(data,rankings=data["rankings"][::-1])):
                before = encode(sample)
                for filters, expected in (({},order), ({"region":["  UnKnOwN  "]}, "134")):
                    opts = self.options(sort="region",direction=direction,filters=filters)
                    self.assertEqual("".join(j["req"] for j in opportunities(sample,opts)),expected)
                self.assertEqual(encode(sample),before)

    def test_other_sort_keys_and_zero(self):
        # View-only edge cases, including placeholders the Importer normally rejects.
        for key in ("title","company","country","score","coverage","published"):
            data = json.loads(encode(self.data))
            entries = data["gaps"]["vacancies"] if key == "published" else data["rankings"]
            known = ((0,1) if key in ("score","coverage") else
                     ("2024-01-01","2024-02-01") if key=="published" else ("Alpha","Unknown Valley"))
            for entry in entries:
                entry[key] = (*known,"  UNKNOWN\t",None)[int(entry["ref"].split("/")[1])-1]
            for direction, order in (("asc","1234"),("desc","2134")):
                opts = self.options(sort=key,direction=direction)
                self.assertEqual("".join(j["req"] for j in opportunities(data,opts)),order)
                if key in ("score","coverage","published"):
                    filters = {"publication":["dated"]} if key=="published" else {"min_"+key:0}
                    self.assertEqual("".join(j["req"] for j in opportunities(data,opts|{"filters":filters})),order[:2])
        with self.assertRaises(ValueError):
            self.options(sort="compensation")

    def test_invalid_configuration(self):
        for invalid in (dict(profile=True),dict(profile="../x"),dict(profile=100),dict(domain="bad"),
                        dict(output="/tmp"),dict(sort="__import__('os')"),dict(direction="random"),
                        dict(filters=None),dict(filters={"country":"IT"}),dict(filters={"country":["XX"]}),
                        dict(filters={"role":["bad"]}),dict(filters={"min_score":False}),
                        dict(filters={"max_days":30}),dict(filters={"min_coverage":101}),
                        dict(filters={"as_of":"2025-02-31","max_days":5}),dict(filters={"script":"go"})):
            with self.assertRaises(ValueError):
                self.options(**invalid)
        (self.base/"dashboard.json").write_text('{"domain":"food","profile":1,"profile":2}')
        with self.assertRaises(ValueError):
            settings(self.base,CONFIG,GEO)
        opts = self.options(filters={"region":['"><script>alert(1)</script>']})
        self.assertNotIn(b"<script>",render(self.data,opts))

    def test_isolated_profile_slots(self):
        d = test_runtime_dist.Distributions()
        d.setUp()
        self.addCleanup(d.doCleanups)
        old = runtime_dist.project
        def provision(name,data):
            if name == "config/domains.json":
                return json.dumps(CONFIG | {"snapshot_sha256":self.pin}).encode()
            return old(name,data)
        with patch.object(runtime_dist,"project",provision):
            root = d.package("analyzer")
        slot = root/".job-private/components/analyzer"
        slot.mkdir(parents=True)
        (slot/"imported.sqlite").write_bytes(self.raw)
        config = slot/"dashboard.json"
        code = "sys.argv=['demo','--intelligence-demo']; runpy.run_module('apps.analyzer',run_name='__main__')"
        export = code.replace("--intelligence-demo","--dashboard-demo")
        output = d.base/"analyzer-data"
        output.chmod(0o700)
        target = output/"dashboard.html"
        for i,domain in enumerate(("power","food","computing","power"),1):
            profile = PROFILE | dict(domain=domain,skills=PROFILE["skills"] if i==1 else [])
            (slot/f"profile-{i:02}.json").write_bytes(encode(profile))
            config.write_bytes(encode(dict(profile=i,domain=domain)))
            d.child(root,code)
            source = slot/f"intelligence-{i:02}.json"
            expected = report(self.rows,profile) | dict(snapshot_sha256=self.pin)
            self.assertEqual(source.read_bytes(),encode(expected))
            if i==4:
                self.assertEqual(expected["market"],self.data["market"])
                self.assertNotEqual(expected["rankings"],self.data["rankings"])
                source.write_bytes(encode(self.data))
                d.child(root,export,1)
                self.assertFalse(target.exists())
                source.write_bytes(encode(expected))
            d.child(root,export)
            html = target.read_bytes()
            self.assertIn(f"Synthetic profile slot {i}".encode(),html)
            self.assertIn(f"Domain · {domain}".encode(),html)
            target.unlink()
        for bad in (dict(profile=2,domain="power"),dict(profile=99,domain="power")):
            config.write_bytes(encode(bad))
            d.child(root,export,1)
            self.assertFalse(target.exists())
