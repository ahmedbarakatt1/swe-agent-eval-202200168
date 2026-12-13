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
| sqlglot-9584 | 1 | 1296.1 | 0 | no | post_test_exit 0 on an unchanged tree; this is not evidence of a fix. Recorded unresolved; the discrepancy is documented in `results/README.md` |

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

## Table 1b - Single-shot scaffold, strict output contract

Same instances and model; the prompt now demands exactly one diff block, hunk headers of the form
`@@ -a,b +c,d @@`, context lines copied verbatim, no index lines and no prose.

| Instance | Status | pre_test_exit | diff_bytes | patch_bytes | post_test_exit | Apply method | resolved |
|---|---|---|---|---|---|---|---|
| sqlglot-9494 | ok | 1 | 1171 | 1171 | 1 | git apply | no |
| sqlglot-9591 | patch_apply_failed | 1 | 490 | - | - | - | no |
| sqlglot-9568 | patch_apply_failed | 1 | 516 | - | - | - | no |
| sqlglot-9584 | ok | 1 | 580 | 580 | 2 | fuzz | no |

Effect of the contract: the applied rate is unchanged (2/4 both times) and the malformed rate is
unchanged (2/4 both times). What changed is patch quality on the instance that applied cleanly -
9494's diff grew from 506 to 1171 bytes and now needs no fuzz, though the fix is still wrong
(post-test 1). 9591's diff shrank to 490 bytes, which reads as truncation rather than malformation.

## Totals across all single-shot episodes

10 episodes over the 4 instances (baseline run, second sample of the two malformed instances,
strict-contract run):

| Stage | Count |
|---|---|
| Pre-test failure reproduced | 10/10 |
| Unified diff generated | 10/10 |
| Diff applied to the working tree | 4/10 |
| Instance resolved (post-test passes) | 0/10 |

## Totals across tool-calling episodes

4 episodes: 0/4 resolved, 0 patch bytes recorded. Three episodes ended at the first prose turn;
one (9584) reached 25 agent turns, ran the test command and called the finish tool claiming success,
but was cancelled before the post-test, so it has no outcome.

## Table 3 - Middleware ablation (headless, two arms)

The question this table answers is narrow: does the shim change what the tool-calling loop can do?
Both arms run the same four instances, the same model, the same `RUNTIME=process` harness and the
same per-instance agent timeout of 420 s. `base_arm` talks to Ollama directly through OpenHands'
own OpenAI-compatible client; `middle_arm` talks to the shim on `127.0.0.1:4011`, which strips the
`reasoning_effort` field Ollama rejects and converts a JSON tool call written as text into a real
`tool_calls` entry. Full detail and the shim's request log: `report/ablation_results.md`.

| Instance | base_arm patch_bytes | base_arm agent_s | middle_arm patch_bytes | middle_arm agent_s |
|---|---|---|---|---|
| sqlglot-9494 | 0 | 11.9 | 0 | 420.1 (hit the cap) |
| sqlglot-9591 | 0 | 11.6 | 0 | 251.9 |
| sqlglot-9568 | 0 | 11.9 | 0 | 233.4 |
| sqlglot-9584 | 0 | 11.9 | 0 | 192.8 |

| Arm | Episodes | Action events | Patches applied | Resolved | Mean agent seconds |
|---|---|---|---|---|---|
| base_arm (no middleware) | 4 | 0 | 0/4 | 0/4 | 11.8 |
| middle_arm (through the shim) | 4 | 4 | 0/4 | 0/4 | 274.6 |

Reading: the middleware does exactly what it was built to do and nothing more. Without it the
episode ends at the first assistant turn in every instance, after about 12 s and with no tool call
at all; with it the loop runs for 193-420 s and the model does call tools. It still produces no
patch, so resolution is 0/4 in both arms and the ablation isolates the loop, not the outcome. The
one instance that reached the cap (9494) is a bounded null result: the timeout was held fixed on
purpose rather than raised to chase a patch.

Aggregate over all recorded episodes in this repository: 22, with 0 resolved in every run.
