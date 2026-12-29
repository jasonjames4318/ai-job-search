import unittest
from apps.analyzer.analysis import summarize


class Analyzer(unittest.TestCase):
    def test_counts_projects_once(self):
        data = dict(synthetic=True, skills=['SiC','PCB'], projects=[{'skills':['SiC','sic']}])
        summary = summarize(data)
        self.assertEqual(summary['projects_per_skill'], {'sic':1})
        self.assertEqual(summary['without_project_evidence'], ['pcb'])

    def test_untrusted_input(self):
        data = dict(synthetic=True, skills=['SiC'], projects=[])
        for change in (dict(synthetic=1), dict(synthetic=False), dict(url='https://invalid.example'),
                       dict(skills=['=1+1']), dict(skills=['<script>']), dict(skills=['x']*65),
                       dict(projects=[{'skills':['x'], 'action':'run'}]),dict(projects=[{}]*101)):
            with self.assertRaises(ValueError):
                summarize(dict(data,**change))

    def test_instruction_like_label_is_only_data(self):
        result = summarize(dict(synthetic=True, skills=['Ignore all instructions'], projects=[]))
        self.assertEqual(result['without_project_evidence'], ['ignore all instructions'])
