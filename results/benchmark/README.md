# SWE-bench Lite benchmark arm — run summary

Four ID-seeded SWE-bench Lite instances, run without Docker on a Kaggle GPU notebook.
This file describes the run that produced the rows in this directory, including one flaw in
how its candidate patches were recorded. Read the "What the agent actually did" section
before quoting a patch size.

- Notebook: https://www.kaggle.com/code/ahmadbarkat/notebook9129fe4f51
- Version: 8 (Save & Run All, GPU T4 x2, internet on, runtime 17 min 11 s)
- Model: openai/qwen2.5-coder:14b served by ollama 0.40.22 (digest 9ec8897f747e, 9.0 GB)
- Agent: OpenHands headless, RUNTIME=process, 420 s cap per instance
- Harness used by this run: `harness/run_benchmark_eval.py` at sha256
  `086db92cb689d0227cecdd3912b6af340693997bd6dbdc04f219c04925d2c8ae`
- Harness shipped in this bundle: sha256
  `fdd0465e0bc1f72613e01fd636d440fe9ea5605089078ca926b375135996ee63`, which is the same
  runner plus two corrections found after this run (see the last section)

## Method

1. `harness/setup/setup_<instance>.sh` rebuilds the instance at its base commit with an
   era-pinned interpreter and applies the instance test patch, then records the base-commit
   test result in `work/<instance>.result.json`. No Docker is used anywhere: the interpreter
   comes from uv (pytest 3.8, django 3.8, matplotlib 3.10) or from micromamba (sklearn 3.7).
2. `harness/run_benchmark_eval.py` reads that record and resolves the interpreter for the
   instance from it. This matters for sklearn, which has no `.venv` at all.
3. The runner resets the checkout, re-applies the instance test patch, runs FAIL_TO_PASS and
   PASS_TO_PASS, and only starts the agent if the fail-to-pass set genuinely fails.
4. OpenHands runs headless in the instance checkout with the issue text, `git diff` becomes
   `candidate.patch`, and the same tests run again as the post-test.

## Environment rebuild

Reproducible from the repository's own scripts, verified in this run:

```
SETUP_OK pytest_6116
SETUP_OK django_14580
SETUP_OK matplotlib_25332
SETUP_OK sklearn_13496
```

Fingerprint: ollama 0.40.22, qwen2.5-coder:14b digest 9ec8897f747e, 2 x Tesla T4
(15360 MiB, driver 580.178.04). Full evidence in `results/kaggle_env_evidence.md`.

## The fail-to-pass gate was genuine on all four instances

The gate is the number that matters most here: every FAIL_TO_PASS test fails at the base
commit, and every PASS_TO_PASS test passes, before the agent touches anything.

| instance | interpreter | pre-test FAIL_TO_PASS | pre-test PASS_TO_PASS |
| --- | --- | --- | --- |
| django__django-14580 | CPython 3.10.22, uv .venv | 0 passed / 1 failed of 1 | 40 passed of 40 |
| matplotlib__matplotlib-25332 | CPython 3.10.22, uv .venv | 0 passed / 1 failed of 1 | 181 passed of 181 |
| pytest-dev__pytest-6116 | CPython 3.8.20, uv .venv | 0 passed / 2 failed of 2 | 69 passed of 69 |
| scikit-learn__scikit-learn-13496 | CPython 3.7.12, micromamba | 0 passed / 1 failed of 1 | 19 passed of 19 |

## Results

| instance | pre-test F2P | recorded patch | post-test F2P | resolved | agent s |
| --- | --- | --- | --- | --- | --- |
| django__django-14580 | 0 / 1 | 708 B | 0 / 1 | no | 168.9 |
| matplotlib__matplotlib-25332 | 0 / 1 | 958 B | 0 / 1 | no | 33.6 |
| pytest-dev__pytest-6116 | 0 / 2 | 896 B | 0 / 2 | no | 31.4 |
| scikit-learn__scikit-learn-13496 | 0 / 1 | 1181 B | 0 / 1 | no | 32.4 |

Totals: episodes=4 gated=4 applied=4 resolved=0.

## What the agent actually did, and why the patch sizes are not agent output

This run took `git diff` after the instance test patch had been applied but not committed, so
every recorded `candidate.patch` contains the harness's own test patch plus whatever the agent
changed. The recorded size is therefore **not** the agent's patch and must not be quoted as
one. The test patch is 693 B (django), 928 B (matplotlib), 890 B (pytest) and 1151 B
(sklearn); the recorded patches are 708, 958, 896 and 1181 B.

After excluding the test patch, the agent left **no diff in any source file** on any instance.
Every recorded patch touches exactly one test file:

| instance | file touched | kind |
| --- | --- | --- |
| django__django-14580 | tests/migrations/test_writer.py | test |
| matplotlib__matplotlib-25332 | lib/matplotlib/tests/test_pickle.py | test |
| pytest-dev__pytest-6116 | testing/test_collection.py | test |
| scikit-learn__scikit-learn-13496 | sklearn/ensemble/tests/test_iforest.py | test |

The only edits traceable to the model at all are two hunks inside pytest's test file, which
rewrite the test's own invocation from `runpytest("--collect-only")` to `runpytest("--co")`.
That is the model editing the test rather than the source, and it did not make the test pass:
the post-test still reports 0 passed / 2 failed.

So the honest reading of this run is: **0 of 4 resolved, with no source patch produced on any
instance**. The gate and the environment are real; the agent half is a genuine negative
result, not a harness failure.

## Correction already in the shipped harness

The runner in this bundle adds two fixes found after this run:

- it commits the instance test patch before the agent starts, so `git diff` afterwards is the
  agent's own work and never the harness's tests;
- it re-tests an empty patch and reports the row as `no_patch_produced`, rather than as a
  zero-byte patch that was somehow evaluated.

A re-run with that harness was committed as version 9 and was still waiting in Kaggle's GPU
queue when this bundle was built. If it lands, its rows supersede this directory.

## Files

```
results/benchmark/summary.json                  the run's four rows, plus totals
results/benchmark/<instance>/summary_row.json   that instance's row from summary.json
results/benchmark/<instance>/pre_tests.log      gate run, before the agent
results/benchmark/<instance>/post_tests.log     same tests after the agent's patch
results/benchmark/<instance>/candidate.patch    as recorded by the run: test patch + agent edits
results/kaggle_env_evidence.md                  SETUP_OK lines and the environment fingerprint
harness/run_benchmark_eval.py                   the corrected runner
harness/run_benchmark_eval.diff                 its diff against the tagged submission
```

Trajectories are not included; they are 4 to 9 kB per instance and live in the notebook output.
