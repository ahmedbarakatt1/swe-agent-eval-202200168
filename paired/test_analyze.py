import json, tempfile, unittest
from pathlib import Path
import analyze as a

class Replay(unittest.TestCase):
    def test_warning_and_missing_cases_survive_export(self):
        folder=a.ROOT/'results/baseline/24576/sphinx-doc__sphinx-10451'
        row=a.measures(folder)
        audit={'warnings':['peak 512'],'expected':32,'valid':1,'incomplete':['other'],'missing':['other'],'invalid':[]}
        with tempfile.TemporaryDirectory() as tmp:
            a.save([row],Path(tmp),audit)
            report=json.loads((Path(tmp)/'summary.json').read_bytes())
            self.assertTrue(report['partial'])
            for k in audit:self.assertEqual(report[k],audit[k])
            self.assertIsNone(report['groups']['baseline_24576']['mean_steps_to_completion'])
            self.assertEqual(report['groups']['baseline_24576']['max_completion'],512)
    def test_distinguish_graded_failures(self):
        grade=dict(resolved=False,status='tested',exit=1,import_exit=0,candidate_bytes=20)
        for change,label in [({},'tests_failed'),({'exit':124},'grader_timeout'),({'import_exit':1},'import_failed'),({'exit':0},'verification_incomplete')]:
            self.assertEqual(a.diagnostic([],grade|change)[0],label)
    def test_reject_incomplete_baseline_for_analysis(self):
        with self.assertRaises(ValueError):a.require_phase([{'phase':'baseline'}]*16, 'baseline')
