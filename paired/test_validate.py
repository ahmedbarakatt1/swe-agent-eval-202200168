"""Offline checks. Synthetic fragments stay in memory; never edit a run."""
import json
import unittest
from unittest.mock import patch

if __package__:
    from . import validate as v
else:
    import validate as v


class Study(unittest.TestCase):
    def test_fixed_inputs(self):
        rows, models = v.inputs()
        self.assertEqual(len(rows), 8)
        self.assertEqual(sum('checks' in r for r in rows.values()), 4)
        self.assertEqual(set(models), {24576, 32768})
        self.assertEqual(len(v.plan(rows)), 32)
        self.assertEqual(len(set(v.plan(rows))), 32)

    def test_sdk_shell_feedback_is_not_a_second_task(self):
        folder = v.RESULTS / 'baseline/32768/sphinx-doc__sphinx-10451'
        if not (folder / 'complete.json').exists():
            self.skipTest('requires the original 32k Sphinx record')
        events = [json.loads(line) for line in (folder / 'events.jsonl').read_bytes().splitlines()]
        row = v.inputs()[0][folder.name]
        agent = json.loads((folder / 'agent.json').read_bytes())
        ids = {x['response_id'] for x in json.loads((folder / 'usage.json').read_bytes())['token_usages']}
        v.check_events(events, agent, row, ids)
        users = [e for e in events if e['source'] == 'user']
        self.assertEqual(len(users), 2)
        users[1]['llm_message']['content'][0]['text'] = row['problem_statement']
        with self.assertRaises(ValueError):
            v.check_events(events, agent, row, ids)

    def test_development_mode_keeps_all_missing_cells_visible(self):
        with patch.object(v, 'RESULTS', v.ROOT / 'nonexistent-test-results'):
            report = v.audit()
            self.assertEqual(len(report['missing']), 32)
            self.assertFalse(v.accept(report, partial=False))
            self.assertTrue(v.accept(report, partial=True))
            report['invalid'].append('corrupt')
            self.assertFalse(v.accept(report, partial=True))

    def test_after_digest_and_context_are_both_required(self):
        _, models = v.inputs()
        model = dict(models[24576], context_length=24576)
        v.check_model(model, 24576, models)
        for change in (dict(context_length=32768), dict(digest='0' * 64), dict(name='other')):
            with self.subTest(change=change), self.assertRaises(ValueError):
                v.check_model(model | change, 24576, models)

    def test_usage_reconciles_even_if_actual_output_exceeds_configuration(self):
        name = 'openai/sw403-instruct-24576:latest'
        turn = dict(prompt_tokens=1000, completion_tokens=512, cache_read_tokens=0,
                    cache_write_tokens=0, reasoning_tokens=0, per_turn_token=1512,
                    response_id='test', context_window=24320, model=name)
        usage = dict(token_usages=[turn], accumulated_token_usage=dict(turn), model_name=name,
                     response_latencies=[dict(response_id='test', model=name, latency=1.0)])
        self.assertEqual(v.check_usage(usage, name, 24576), {'test'})
        for field, value in [('completion_tokens', 100), ('prompt_tokens', True),
                             ('cache_read_tokens', -1), ('context_window', 32768)]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                v.check_usage(usage | {'token_usages': [turn | {field: value}]}, name, 24576)


class Resolution(unittest.TestCase):
    def setUp(self):
        self.case = dict(command='pytest', test_patch_sha256='a' * 64, repo='tobymao/sqlglot')
        self.patch = b'unit test candidate'
        self.files = {'tests.log': b'1 passed\n', 'import.log': b'/work/sqlglot/__init__.py\n',
                      'apply.log': b''}
        self.grade = dict(command='pytest', test_sha256='a' * 64, control=False,
                          patch_sha256=v.sha(self.patch), candidate_bytes=len(self.patch),
                          status='tested', seconds=1, exit=0, import_exit=0, resolved=True,
                          tests_sha256=v.sha(self.files['tests.log']))

    def check(self, **changes):
        v.check_grade(self.grade | changes, self.case, self.patch, self.files)

    def test_pass_requires_two_zero_exits_and_matching_hashes(self):
        self.check()
        for changes in [dict(control=True), dict(exit=1), dict(import_exit=1), dict(exit=False),
                        dict(exit=None), dict(seconds=float('nan')), dict(resolved=1),
                        dict(candidate_bytes=0), dict(patch_sha256=''), dict(test_sha256=''),
                        dict(tests_sha256=''), dict(resolved=False)]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.check(**changes)
        self.check(exit=1, resolved=False)
        self.files['tests.log'] = b'0 passed'
        with self.assertRaises(ValueError):
            self.check(tests_sha256=v.sha(self.files['tests.log']))

    def test_empty_patch_never_earns_credit(self):
        self.patch = b''
        del self.files['apply.log']
        self.grade.update(patch_sha256=v.sha(b''), candidate_bytes=0, status='empty patch; tested base')
        self.check(resolved=False)
        with self.assertRaises(ValueError):
            self.check()

    def test_policy_rejections_have_no_test_exit_or_verdict(self):
        self.files = {'apply.log': b''}
        for key in ('exit', 'import_exit', 'seconds', 'tests_sha256'):
            del self.grade[key]
        self.check(status='source policy', resolved=False)
        with self.assertRaises(ValueError):
            self.check(status='source policy', exit=0, resolved=False)
        with self.assertRaises(ValueError):
            self.check(status='source policy')

    def test_lite_checks_all_named_tests_not_just_all_pass_flag(self):
        self.case.update(checks={'a', 'b'}, repo='django/django')
        self.files['import.log'] = b'/work/django/__init__.py\n'
        with self.assertRaises(ValueError):
            self.check()
        for checks in ({'a': 'PASSED'}, {'a': 'PASSED', 'b': 'MISSING'}, {}):
            self.files['verdict.json'] = json.dumps(dict(checks=checks, all_pass=True)).encode()
            with self.assertRaises(ValueError):
                self.check()
        self.files['verdict.json'] = b'{"checks":{"a":"PASSED","b":"PASSED"},"all_pass":true}'
        self.check()
        self.files['verdict.json'] = b'{"checks":{"a":"PASSED","b":"MISSING"},"all_pass":false}'
        self.check(resolved=False)


if __name__ == '__main__':
    unittest.main()
