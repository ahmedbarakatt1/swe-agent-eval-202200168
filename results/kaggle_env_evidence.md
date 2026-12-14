# SW403 — SWE-bench Lite: Kaggle environment evidence

Notebook: https://www.kaggle.com/code/ahmadbarkat/notebook9129fe4f51
Version: 8, "Save & Run All (Commit)", GPU T4 x2, no Docker
Captured from the version log on 2026-12-14 at 08:26 EET.

## Fingerprint

| Item | Value |
| --- | --- |
| ollama | 0.40.22 |
| model | qwen2.5-coder:14b, digest 9ec8897f747e, 9.0 GB |
| GPU | 2 x Tesla T4, 15360 MiB each, driver 580.178.04 |
| OpenHands | `uv tool install openhands --python 3.12 --with authlib --with joserfc` (SDK at /root/.local/share/uv/tools/openhands/lib/python3.12/site-packages/openhands) |
| Agent runtime | RUNTIME=process (no Docker daemon on Kaggle) |

## Environment rebuild, four assigned instances (no Docker)

Each instance is rebuilt by its own script in `harness/setup/`, from the base commit,
with an era-pinned interpreter, and then its FAIL_TO_PASS and PASS_TO_PASS sets are run
once at the base commit.

```
SETUP_OK pytest_6116
SETUP_OK django_14580
SETUP_OK matplotlib_25332
SETUP_OK sklearn_13496
```

## Base-commit test results recorded by the setup scripts

From `work/<instance>.result.json`, written by `harness/setup/run_instance_tests.py`:

| Instance | Interpreter | FAIL_TO_PASS | PASS_TO_PASS |
| --- | --- | --- | --- |
| django__django-14580 | CPython 3.10 (.venv) | 0 passed, 1 failed of 1 | 40 passed of 40 |
| matplotlib__matplotlib-25332 | CPython 3.10 (.venv) | 0 passed, 1 failed of 1 | 181 passed of 181 |
| pytest-dev__pytest-6116 | CPython 3.8 (.venv) | 0 passed, 2 failed of 2 | 69 passed of 69 |
| scikit-learn__scikit-learn-13496 | CPython 3.7.12 (micromamba, conda-forge) | 0 passed, 1 failed of 1 | 19 passed of 19 |

Every FAIL_TO_PASS test fails at the base commit and every PASS_TO_PASS test passes,
which is the precondition for the instance to be a valid fail-to-pass instance.

## Timing

The environment half (ollama install and model pull, OpenHands install, four instance
rebuilds and their base-commit test runs) completed at 678 s of notebook time.
