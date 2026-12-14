"""Run directly with -B from the paired checkout; no evaluated code is imported."""
import json
import unittest

import path_probe as probe


class SuggestionTests(unittest.TestCase):
    def test_prefers_longest_component_suffix_independent_of_order(self):
        request = "sqlglot/typo/sql/parsers/example.py"
        best = "sqlglot/sql/parsers/example.py"
        paths = ["sqlglot/parsers/example.py", best, "sqlglot/dialects/example.py"]
        for order in (paths, paths[::-1]):
            self.assertEqual(probe.suggest(request, order), best)

    def test_abstains_without_one_safe_missing_path_correction(self):
        request = "sqlglot/typo/parsers/example.py"
        real = "sqlglot/parsers/example.py"
        for label, paths in {
            "tie": [real, "sqlglot/other/parsers/example.py"],
            "already tracked": [request, real],
            "unknown basename": ["sqlglot/parsers/examples.py"],
            "case mismatch": ["sqlglot/parsers/Example.py"],
            "basename alone": ["sqlglot/not_parsers/example.py"],
            "outside package": ["other/parsers/example.py"],
            "test subtree": ["sqlglot/tests/parsers/example.py"],
            "over 120 bytes": ["sqlglot/" + "x" * 110 + "/parsers/example.py"],
            "oversize still ties": [real, "sqlglot/" + "x" * 110 + "/parsers/example.py"],
        }.items():
            with self.subTest(label=label):
                self.assertIsNone(probe.suggest(request, paths))
        for prefix in ("/work/sqlglot", "tests", "sqlglot/../unsafe", "sqlglot/$(cmd)"):
            with self.subTest(prefix=prefix):
                self.assertIsNone(probe.suggest(prefix + "/parsers/example.py", [real]))


class BaselineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = probe.report()

    def test_nonzero_on_tracked_path_is_not_a_missing_file(self):
        later = [row for row in self.data["lookups"] if row["action_line"] == 11]
        self.assertEqual(len(later), 1)
        self.assertEqual(later[0], {
            "context": 32768, "action_line": 11, "query": "class Show",
            "path": "sqlglot/parsers/snowflake.py", "exit": 1,
            "diagnosis": "tracked_no_text_match", "suggestion": None,
        })

    def test_first_recorded_lookups_use_the_buggy_tree(self):
        report = self.data
        self.assertEqual(report["base_commit"], "e56e68afc9ea2277a43e6a00f3810be4d70183eb")
        first = [row for row in report["lookups"] if row["action_line"] == 3]
        self.assertEqual([row["context"] for row in first], [24576, 32768])
        for row in first:
            self.assertEqual(row["query"], "SHOW SEMANTIC")
            self.assertEqual(row["path"], "sqlglot/sql/parsers/snowflake.py")
            self.assertEqual(row["exit"], 128)
            self.assertEqual(row["diagnosis"], "missing_path")
            self.assertEqual(row["suggestion"], "sqlglot/parsers/snowflake.py")

    def test_inconsistent_or_unsupported_evidence_is_rejected(self):
        with self.assertRaises(ValueError):
            probe.lookup(32768, 3, {"sqlglot/sql/parsers/snowflake.py"})
        with self.assertRaises(ValueError):
            probe.lookup(32768, 11, set())
        with self.assertRaises(ValueError):
            probe.lookup(32768, 5, set())  # extra token after the path

    def test_different_tool_call_is_not_the_observation(self):
        from unittest.mock import patch
        from io import StringIO
        from pathlib import Path
        log = probe.PAIRED / 'results/baseline/32768' / probe.INSTANCE / 'events.jsonl'
        lines = log.read_text(encoding='utf-8').splitlines()
        lines[3] = json.dumps({**json.loads(lines[3]), 'tool_call_id':'mismatched'})
        with patch.object(Path, 'open', return_value=StringIO('\n'.join(lines))):
            with self.assertRaisesRegex(ValueError, 'paired shell'):
                probe.lookup(32768, 3, set())

    def test_diagnostic_is_repeatable_and_reports_adversarial_controls(self):
        self.assertEqual(self.data["mode"], "offline_unscored")
        self.assertEqual(self.data["synthetic_suggestions"], {
            "ambiguous": None, "unknown_basename": None, "basename_only": None,
        })
        rendered = probe.render()
        self.assertEqual(rendered, probe.render())
        self.assertEqual(json.loads(rendered), self.data)


if __name__ == "__main__":
    unittest.main()
