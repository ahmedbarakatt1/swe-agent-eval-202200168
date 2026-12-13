# Results - raw artifacts

Every number in `report/results_tables.md`, `analysis/metrics.csv` and `analysis/failure_taxonomy.csv`
comes from these files.

## Layout

```
results/
  baseline/                   the no-middleware condition of the Part 3 ablation (run id base_arm)
  intervention/               the middleware condition (run id middle_arm)
  pilot/                      earlier scaffold comparison: fuzz1, fuzz2, oneshot*, strict1, batch
  episodes.json               one record per episode, each with the file its numbers came from
  summaries/<run>.json        the harness's own summary.json for that run, as printed in the session
  artifacts.json              verbatim contents of the small per-instance files, keyed by run/instance
  trajectories/<run>/<inst>/  the OpenHands event log, for the runs that wrote one
```

The split follows the brief: `baseline/` is the system before the intervention, `intervention/` is
the same system through the proxy middleware, and `pilot/` holds the earlier scaffold comparison
(single-shot vs tool-calling) that motivated the intervention. The ablation's raw artifacts are in
the saved Kaggle version output linked from each directory's README, because a notebook cannot
write into this repository.

Per instance the harness writes:

- `candidate.patch` - the diff the agent left in the working tree, byte for byte
- `prompt.txt` - the exact prompt handed to the agent (tool-calling runs)
- `pre_test.log`, `post_test.log` - the test-runner output before and after
- `trajectory_size.txt` - size of `trajectory.jsonl` in the Kaggle session

## Where the numbers come from

`results/episodes.json` is the machine-readable record that `analysis/parse_trajectories.py` reads.
Each record carries a `source` field:

- `results/summaries/<run>.json` - the harness wrote that value itself.
- a `report/results_tables.md` transcription, for three `batch` episodes: `run_eval.py` rewrites the
  top-level `summary.json` on every invocation, so only the last episode of the `batch` run
  (`sqlglot-9584`) survived in the session. The other three were recorded in the session output at
  the time and are transcribed here; their `agent_seconds` was only ever printed as approximately
  100 s, so the exact value is left empty rather than invented.

`analysis/metrics.csv` is generated from `episodes.json` plus the files in this tree:

```
python analysis/parse_trajectories.py
```

It writes `analysis/metrics.csv` and `analysis/failure_taxonomy.csv`. Columns that the artifacts
cannot supply are left empty. `steps` counts tool-call events parsed out of the trajectory; token
counts are empty because the OpenHands event log for these runs carries no usage block.

## Where the full trajectories are

`trajectory.jsonl` is the OpenHands CLI event log for a tool-calling episode. Only the four `batch`
runs wrote one - the single-shot harness (`harness/oneshot.py`) recorded the model's response and
the resulting patch but not an event log, so `fuzz1`, `fuzz2`, `oneshot*` and `strict1` have no
trajectory file. For those runs the evidence is `candidate.patch` plus the pre/post test logs.

The notebook UI caps what one read can return, so the logs were pulled out of the session in
chunks and reassembled here:

| file | original size (characters) | what is in this repo |
|---|---|---|
| `batch/sqlglot-9494/trajectory.jsonl` | 41,857 | complete |
| `batch/sqlglot-9568/trajectory.jsonl` | 14,679 | complete |
| `batch/sqlglot-9591/trajectory.jsonl` | 15,556 | complete |
| `batch/sqlglot-9584/trajectory.head_tail.txt` | 612,173 | first 8,000 and last 6,000 characters, with an explicit truncation marker |

The transferred copies are the CLI's printed output with ANSI escape sequences removed by the
notebook renderer (about 2% of the characters); the JSON event lines themselves are intact. The
612 KB log was not transferred in full: it is the runaway episode and the head plus tail carry the
behaviour (the tool calls, and the finish-tool claim at the end). Nothing was trimmed silently.

## Two things a reader should not misread

1. `batch/sqlglot-9584` in `results/summaries/batch.json` records `post_test_exit: 0` with
   `patch_bytes: 0` and `resolved: false`. An exit-0 post-test with an empty diff cannot be a fix:
   the working tree was unchanged. The earlier session note said this episode was cancelled before
   the post-test ran; the summary file says it completed. Both statements are recorded here as they
   were observed, and the episode is counted as unresolved.
2. `fuzz2` repeats the two instances whose diffs failed to apply. `sqlglot-9568` produced a
   538-byte diff on both runs, byte for byte, which is what a temperature-0 model does; resampling
   cannot fix a malformed diff.

## Run ids

| run id | scaffold | what it is |
|---|---|---|
| batch | tool-calling | OpenHands + qwen2.5-coder:14b through the logging shim |
| oneshot, oneshot3 | single-shot | one prompt, one diff, apply, post-test (superseded by fuzz1) |
| oneshot9584 | single-shot | sqlglot-9584 only (superseded by fuzz1) |
| fuzz1, fuzz2 | single-shot | same, with a GNU patch fuzz fallback for diffs git apply refused |
| strict1 | single-shot | strict output contract: one diff block, @@ headers, verbatim context |

## Environment caveat

The Kaggle notebook has no Docker daemon, so OpenHands ran with `RUNTIME=process`: the agent's
shell ran in the notebook container next to the model, not in the per-task container the harness
expects. `harness/docker-compose.yml` is the containerised configuration that was written but could
not be executed here. This is a threat to validity for any comparison against a published
SWE-bench harness, and it is stated in the report.
