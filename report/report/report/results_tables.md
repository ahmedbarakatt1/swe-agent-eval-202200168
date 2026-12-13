# Results tables (real runs)

All numbers below come from `summary.json` files written by the harness after running the
commands it records. Model: `qwen2.5-coder:14b` (Ollama digest `9ec8897f747e`, 9.0 GB) on a
Kaggle NVIDIA T4 x2 session, process runtime (no Docker available).

## Table 1 - Single-shot patch scaffold

`harness/oneshot.py`: clone at base commit, apply the PR's test patch, run the pre-test, send the
issue + failing test tail + candidate files in one prompt, ask for a unified diff, apply it, run
the post-test.

| Instance | Status | pre_test_exit | llm_seconds | diff_bytes | patch_bytes | post_test_exit | Apply method | resolved |
|---|---|---|---|---|---|---|---|---|
| sqlglot-9494 | ok | 1 | 11.0 | 506 | 506 | 1 | fuzz | no |
| sqlglot-9591 | patch_apply_failed | 1 | 31.8 | 1791 | - | - | - | no |
| sqlglot-9568 | patch_apply_failed | 1 | 12.3 | 538 | - | - | - | no |
| sqlglot-9584 | ok | 1 | 9.2 | 583 | 583 | 2 | fuzz | no |

Outcome counts: 4/4 reproduced the failing pre-test, 4/4 produced a unified diff,
2/4 applied (with `patch -p1 -l --fuzz=3` after `git apply` refused), 0/4 resolved.

Failure detail:
- 9591 and 9568: the model's diff is malformed (`corrupt patch at line 19`, `malformed patch at
  line 18`), so neither `git apply` nor GNU `patch` could parse it.
- 9494: the patch applied, but the post-test still failed (4 failed, 80 passed) - the fix was in
  the wrong place.
- 9584: the patch applied and broke the module (`SyntaxError` at `sqlglot/parser.py:1237`), so the
  test file could not even be collected (`post_test_exit 2`).

## Table 2 - Tool-calling scaffold

OpenHands CLI driving the same model through a shim that converts a JSON tool call written as
text into a real `tool_calls` entry.

| Instance | pre_test_exit | agent_seconds | patch_bytes | resolved | Note |
|---|---|---|---|---|---|
| sqlglot-9494 | 1 | 97.4 | 0 | no | episode ended at the first prose turn |
| sqlglot-9591 | 1 | ~100 | 0 | no | episode ended at the first prose turn |
| sqlglot-9568 | 1 | ~100 | 0 | no | episode ended at the first prose turn |
| sqlglot-9584 | 1 | >1800 | - | not measured | 25 agent turns, ran pytest, called the finish tool claiming success; cancelled before the harness ran the post-test |

## Failure taxonomy (counted, not estimated)

Tool-calling scaffold (4 episodes):
- F1 Prose turn terminates the episode: 3 (9494, 9591, 9568). The model answers with prose, the
  shim cannot convert it, OpenHands sees no tool call and ends the conversation.
- F2 Wrong tool selected: present in all productive turns observed - the model chose `terminal`
  (running `make style unit`, `python -m pytest`) instead of `file_editor` for edits.
- F3 Runaway episode: 1 (9584), where the loop was productive but long enough to exceed the
  observation window.

Single-shot scaffold (4 episodes):
- F4 Malformed diff: 2 (9591, 9568). The model emits a diff whose hunk headers do not parse.
- F5 Patch applies but the fix is wrong: 1 (9494), post-test still fails.
- F6 Patch applies and breaks the module: 1 (9584), `SyntaxError`, tests cannot be collected.

## What the comparison shows

Both scaffolds reproduce the bug (4/4 pre-test failures in both) and neither resolves an instance.
They fail at different stages: the tool-calling loop never reaches an edit because it stops on
prose; the single-shot path always reaches a diff but cannot always apply it, and when it applies
it the change is usually wrong. That is the honest headline: for a 14B local model on this
hardware, patch *generation* is not the bottleneck in the single-shot path - patch *correctness*
is; in the tool-calling path the bottleneck is the tool-use loop itself.
