import unittest
from unittest.mock import patch
import decision as d

class Gate(unittest.TestCase):
    def test_incomplete_data_blocked(self):
        with self.assertRaises(ValueError):d.build([])
    def test_require_unique_dominant_failure_and_matching_paths(self):
        rows=[{'failure':s, 'resolved':0} for s in ('shell_error_no_diff','out_of_scope')]
        self.assertFalse(d.eligible(rows,[1,0]))
        rows.append(rows[0]);self.assertFalse(d.eligible(rows,[0,1,0]))
        self.assertTrue(d.eligible(rows,[1,0,1]))
    def test_real_searches_exclude_finish_and_failed_edit(self):
        import analyze
        folder=analyze.ROOT/'results/baseline'
        def calls(c,k):return d.lookup_errors(analyze.events(folder/str(c)/k/'events.jsonl'))
        self.assertEqual(calls(24576,'sqlglot-9494'),[4,6,12,14])
        self.assertEqual(calls(32768,'sphinx-doc__sphinx-10451'),[])
        self.assertEqual(calls(24576,'sqlglot-9591'),[4,6,8,10,12])
