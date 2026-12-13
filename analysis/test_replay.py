"""Audit tests: run python -m unittest discover -s analysis -p test_replay.py."""
import json
from pathlib import Path
import tempfile
import unittest
import parse_trajectories as p


class Replay(unittest.TestCase):
    def test_checked_in_layout(self):
        path, name = p.find_trajectory('batch', 'sqlglot-9494')
        self.assertEqual(name, 'trajectory.jsonl')
        self.assertEqual(p.parse_trajectory(path)[0], 8)

    def test_action_not_observation_or_message(self):
        with tempfile.TemporaryDirectory() as t:
            file = Path(t, 'trajectory.jsonl')
            events = [{'kind':'MessageEvent','tool_calls':[]}, {'kind':'ActionEvent','tool_name':'x','id':'a'}, {'kind':'ObservationEvent','tool_name':'x','action_id':'a'}]
            file.write_text('\n'.join(map(json.dumps, events)), encoding='utf8')
            self.assertEqual(p.parse_trajectory(file), (1, None, None))

    def test_excerpt_is_not_complete(self):
        path = Path(p.ROOT, 'results/baseline/batch/sqlglot-9584/trajectory.head_tail.txt')
        self.assertEqual(p.parse_trajectory(path)[0], None)

    def test_missing_patch_is_not_zero(self):
        self.assertNotEqual(p.classify({'patch_bytes':None}, '', None)[0], 'no_patch_produced')

    def test_error_with_no_action(self):
        rows, _ = p.analyze()
        base = [r for r in rows if r['run_id']=='base_arm']
        self.assertEqual(len(base),4)
        for r in base:
            self.assertEqual((r['steps'], r['failure_class'], r['error_lines']), (0,'unsupported_thinking','10'))

    def test_middleware_and_timeout(self):
        rows, failures = p.analyze()
        self.assertEqual((len(rows),len(failures)),(22,22))
        mid = [r for r in rows if r['run_id']=='middle_arm']
        self.assertEqual(sum(r['steps'] for r in mid),32)
        self.assertEqual(sum(r['observations'] for r in mid),24)
        self.assertEqual(sum(r['matched_actions'] for r in mid),24)
        self.assertEqual([r['instance_id'] for r in mid if r['failure_class']=='agent_timeout'],['sqlglot-9494'])
        self.assertTrue(all(r['prompt_tokens'] is None for r in mid))

    def test_usage_scope(self):
        self.assertEqual(p.arm_usage()['total_tokens'],1854678)
        with self.assertRaises(ValueError):
            p.usage_rows([{'phase':'recv'}])

    def test_missing_trace_does_not_mean_no_errors(self):
        trace = p.inspect_trace(None)
        self.assertIsNone(trace['thinking_error'])
        self.assertIsNone(trace['validation_errors'])

    def test_incomplete_record_rejected(self):
        with self.assertRaises(ValueError):
            p.check_record({}, {})

    def test_first_error_is_not_a_model_reply(self):
        rows, _ = p.analyze()
        self.assertTrue(all(row['agent_messages']==0 for row in rows if row['run_id']=='base_arm'))

    def test_source_conflict(self):
        record = p.load(p.RESULTS/'baseline/base_arm/summary.json')['results'][0]
        p.check_record(record, record)
        with self.assertRaisesRegex(ValueError, 'patch_bytes'):
            p.check_record(dict(record,patch_bytes=3),record)
