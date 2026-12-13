# Failure taxonomy

Applied to the normalised trajectories produced by `harness/trajectory.py` (one `events.jsonl` per task).
Each failed task gets exactly one primary label plus any secondary labels.

| label | what it looks like in the trajectory | how it is detected |
|---|---|---|
| `localisation_error` | edits files unrelated to the failing test, or never opens the file the traceback names | first failing test's file path never appears in a `read`/`write` action |
| `reproduction_failure` | never runs the test command, or runs it before making any edit and then stops | `ran_tests == false`, or tests run only once with no edit between |
| `edit_does_not_compile` | patch introduces a syntax or import error; test run fails with `SyntaxError`/`ImportError` not seen before | post-test log contains a new error class absent from the pre-test log |
| `over_broad_edit` | patch touches more files than the fix needs, or rewrites tests | patch file count above threshold, or any `tests/` path in the diff |
| `regression` | target test passes but previously passing tests break | post-test exit != 0 while the target test id passes |
| `no_patch` | agent stops with an empty diff | `patch_bytes == 0` |
| `budget_exhausted` | agent hits the step or wall-clock limit mid-edit | harness timeout code 124, or step count at the configured maximum |
| `tool_misuse` | repeated failing shell commands (bad paths, wrong cwd, missing venv) | three or more identical failing commands in a row |

The parser writes counts per label into `analysis/failure_counts.json`; the report's Table 3 is filled
from that file only.
