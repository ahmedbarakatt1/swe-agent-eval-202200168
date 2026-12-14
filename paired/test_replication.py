from pathlib import Path
import unittest,sys,subprocess
class Replication(unittest.TestCase):
    def test_strict_audit_requires_new_evidence(self):
        root=Path(__file__).resolve().parent
        run=subprocess.run([sys.executable,'-B',str(root/'replicate.py'),'--audit'],capture_output=True,text=True)
        n=len(list((root/'replication/results/corrected').glob('*/*/complete.json')))
        self.assertIn(f'Validated {n}/16 corrected',run.stdout)
        self.assertEqual(run.returncode,0 if n==16 else 1)
    def test_no_replacement(self):
        import replicate
        self.assertFalse(replicate.pending(replicate.ROOT/'results/baseline/24576/sqlglot-9494'))
        with self.assertRaises(RuntimeError):replicate.pending(replicate.ROOT/'diagnostics/original')
