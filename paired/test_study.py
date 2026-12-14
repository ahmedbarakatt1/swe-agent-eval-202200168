import unittest
from pathlib import Path
import analyze, compare

class Study(unittest.TestCase):
    def test_corrected_rows_must_use_proxy_not_default_zero(self):
        # Route an existing, real proxy fixture through corrected dispatch.
        row=analyze.measures(compare.ROOT/'results/intervention/32768/sphinx-doc__sphinx-10451')
        r=compare.enrich(dict(row,phase='corrected'), compare.notes('intervention'))
        self.assertEqual((r.get('relay_calls'),r.get('usage_gap')),(6,1))

    def test_baseline_regression(self):
        import study
        data=study.phase_rows('baseline')
        g=study.group(data)
        self.assertEqual((g['n'],g['solved'],g['empty'],g['actions'],g['observations']),(16,0,14,89,89))
        self.assertEqual((g['lookup_errors'],g['shell'],g['lookups'],g['modal_with_miss']),(42,85,73,12))
        self.assertEqual((g['prompt'],g['completion']),(211622,10547))
        self.assertIsNone(g['mean_steps_to_completion'])
        self.assertAlmostEqual(g['miss_per_shell'],42/85)
        self.assertIsNone(g['relay_calls'])
        self.assertEqual(g['feedback'],1)

    def test_no_exposure_cannot_be_counted_as_treatment(self):
        import study
        g=study.group(study.phase_rows('intervention'))
        self.assertEqual((g['relay_calls'],g['calls'],g['hints'],g['exposed'],g['usage_gap']),(90,89,0,0,1))
        self.assertEqual(g['limits'],12)
        self.assertGreaterEqual(g['length_finishes'],1)

    def test_pairing_rejects_loss_or_replacement(self):
        import study
        b=study.phase_rows('baseline')
        rows=b+study.phase_rows('intervention')+[dict(r,phase='corrected') for r in b]
        with self.assertRaises(ValueError):study.contrasts(rows[:-1])
        with self.assertRaises(ValueError):study.contrasts(rows[:-1]+[rows[-2]])
        rows[-1]['lookup_errors']+=1
        a,c=study.contrasts(rows)
        self.assertEqual((len(a),len(c)),(16,24))
        self.assertEqual(sum(r['delta_lookup_errors'] for r in a),1)
        self.assertEqual(sum(r['delta_lookup_errors'] for r in c if r['phase']=='corrected'),3)

    def test_receipts_match_observed_preceding_errors(self):
        import study
        wire=[dict(turns_in_request=2,triggered=False),dict(turns_in_request=4,triggered=True)]
        self.assertEqual(study.exposure(wire,[4,6]),(1,'4'))
        with self.assertRaises(ValueError):study.exposure(wire,[6])

    def test_seal_accounts_for_bytes_and_membership(self):
        from tempfile import TemporaryDirectory
        import study
        with TemporaryDirectory() as d:
            root=Path(d); (root/'results').mkdir(); p=root/'results/fixture'
            p.write_bytes(b'a\r\n');seal=study.inventory(root)
            self.assertIn('results/fixture',seal)
            p.write_bytes(b'a\n');self.assertNotEqual(study.inventory(root),seal)
            p.write_bytes(b'a\r\n');(root/'results/extra').touch()
            self.assertNotEqual(study.inventory(root),seal)
