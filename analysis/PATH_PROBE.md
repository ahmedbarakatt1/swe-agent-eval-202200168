# SQLGlot #9591 — offline, unscored path probe

In both original baseline contexts (24576 and 32768), the first `git grep` for `SHOW SEMANTIC` named `sqlglot/sql/parsers/snowflake.py`. Git reported an unknown revision or path (exit 128). The file is absent from the buggy tree. Only **`sqlglot/parsers/snowflake.py`** matches the final `parsers/snowflake.py` components. In 32768 the agent later searched that tracked file for `class Show`: exit 1 with no output means no text match, **not** a missing path. No hint there.

Evidence: `paired/results/baseline/<context>/sqlglot-9591/events.jsonl`, action/observation lines 3–4 in both contexts and 11–12 in 32768. The probe pairs IDs, validates these simple searches as data and never runs logged commands. Set `SW403_CACHE` to the directory containing the bare `sqlglot.git` mirror if different from the example below. This conservative suffix matcher tests the tracked-file idea from a Gemini 4 Neon Extra High methods consultation; it does not perform arbitrary fuzzy substitutions or change the initial prompt. It verifies `paired/live_repo_manifest.json`'s base against the pinned commit below. Git lists names only, equivalent here to tracked paths in a pristine checkout.

```bash
cd D:/SW403-paired
git --no-replace-objects --no-lazy-fetch --git-dir=D:/SW403-lab/inputs/sqlglot.git ls-tree -r --name-only e56e68afc9ea2277a43e6a00f3810be4d70183eb -- sqlglot/sql/parsers/snowflake.py sqlglot/parsers/snowflake.py sqlglot/dialects/snowflake.py
D:/SW403-lab/.venv/Scripts/python.exe -B -X utf8 analysis/test_path_probe.py -v
D:/SW403-lab/.venv/Scripts/python.exe -B -X utf8 analysis/path_probe.py --write
D:/SW403-lab/.venv/Scripts/python.exe -B -X utf8 analysis/path_probe.py --check
```

`--write` regenerates only `analysis/path_probe.json`; `--check` compares bytes without writing. The full probe uses `ls-tree -r --name-only -z` scoped to `sqlglot/` (186 eligible non-test Python paths). It emits at most one path of at most 120 UTF-8 bytes: unique longest case-sensitive component suffix, exact basename plus at least its immediate parent. It abstains on ties, unknown names, basename alone, unsafe paths or existing files. The synthetic tie uses a separate two-path fixture; the other synthetic queries use the real tree.

This is a path-only check of selected observations, not a replay. It cannot establish that the original search text would match, or that any edit or score would improve. No package contents, test suite, solutions or grades are used. No output goes to the evaluated agent or scoring pipeline.
