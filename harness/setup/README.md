# Environment rebuild for the four assigned SWE-bench Lite instances

No Docker. Each instance is a real git checkout at its base commit plus an
era-pinned Python environment, then the instance's test patch and nothing else.

What is stored here is only what the benchmark publishes about the tests:
`test_patch`, `FAIL_TO_PASS`, `PASS_TO_PASS`, `base_commit`, `version`,
`problem_statement`. The gold patch and any hint text are never fetched or
written, so nothing in this tree can leak a solution into an agent prompt.

## Requirements

- `git`, `uv` (for CPython 3.8/3.10), `curl`, `tar`
- `gcc`, `g++`, `make`, `cmake`, `pkg-config` (matplotlib builds freetype and a
  C++ extension; scikit-learn builds its Cython extensions)
- Network access: GitHub (repo fetch by SHA), PyPI, conda-forge (micromamba),
  and sourceforge/savannah for matplotlib's freetype tarball

## Commands

Fetch the dataset fields first (writes `manifests/instance_tests/`):

    python3 harness/setup/fetch_instance_fields.py --out-dir manifests/instance_tests

Then one script per instance, from the repo root:

    ROOT=$PWD bash harness/setup/setup_pytest_6116.sh
    ROOT=$PWD bash harness/setup/setup_django_14580.sh
    ROOT=$PWD bash harness/setup/setup_matplotlib_25332.sh
    ROOT=$PWD bash harness/setup/setup_sklearn_13496.sh

Each script checks out the base commit, builds the environment, applies the
test patch, runs `FAIL_TO_PASS` and `PASS_TO_PASS`, and writes
`work/<instance>.result.json`. `WORKDIR` and `META` can be overridden; nothing
outside `WORKDIR` is written.

Run the tests again without rebuilding:

    python3 harness/setup/run_instance_tests.py \
        --instance pytest-dev__pytest-6116 \
        --repo-dir work/pytest-dev__pytest-6116 \
        --python work/pytest-dev__pytest-6116/.venv/bin/python \
        --meta manifests/instance_tests/pytest-dev__pytest-6116.json

## Results at the base commit (measured, 1 vCPU / 2 GB)

| instance | python | FAIL_TO_PASS at base | PASS_TO_PASS | env build |
| --- | --- | --- | --- | --- |
| pytest-dev__pytest-6116 | 3.8.20 (uv) | 2 failed / 2 | 69 passed / 69 | 21 s |
| django__django-14580 | 3.10.12 (uv) | 1 failed / 1 | 40 passed / 40 (of 49 ids, see below) | 4 s |
| matplotlib__matplotlib-25332 | 3.10.12 (uv) | 1 failed / 1 | 181 passed / 181 | 50 s |
| scikit-learn__scikit-learn-13496 | 3.7.12 (conda-forge) | 1 failed / 1 | 19 passed / 19 | 2 min 35 s |

Those four figures are the four scripts run back to back from an empty workdir
on this machine, 3 min 50 s in total, which is the portability check: the same
four scripts produced the same F2P/P2P verdicts a second time.

Raw run logs and per-instance JSON are in `results/environment_rebuild/`.

## Pins that matter, and why

- **pytest 6116**: `setuptools==68.0.0`, not 59. With setuptools 59 the editable
  install fails (`build_meta` has no `build_editable`). `SETUPTOOLS_SCM_PRETEND_VERSION=5.2.0`
  because the shallow clone has no tags and `setup.py` is `use_scm_version`.
- **django 14580**: nothing beyond `uv pip install -e .`; `setup.cfg` carries
  asgiref, pytz, sqlparse. Test ids in the dataset are unittest style
  (`name (module.Class)`) and are converted to `runtests.py` labels.
- **matplotlib 25332**: `pyparsing==3.0.9`. matplotlib 3.7 calls
  `ParserElement.enablePackrat`, pyparsing 3.3 raises a
  `PyparsingDeprecationWarning`, and the repo's `tox.ini` sets
  `filterwarnings = error`, so collection of `test_pickle.py` errors out before
  any test runs. Also `pybind11==2.11.1`, `numpy==1.24.4`, and
  `SETUPTOOLS_SCM_PRETEND_VERSION=3.7.0.dev0`. freetype is built in-tree by
  `setupext.py` (cmake), so no system freetype headers are needed.
- **scikit-learn 13496**: Python **3.7**, not 3.8+. sklearn 0.21 vendors joblib
  0.13 / cloudpickle 0.6, whose `_make_cell_set_template_code` builds
  `types.CodeType` with the pre-3.8 argument order; on 3.8 `import sklearn`
  dies with `TypeError: an integer is required (got type bytes)`. `uv` has no
  CPython 3.7, so the interpreter comes from conda-forge via micromamba:
  `python=3.7 numpy=1.19 scipy=1.4 cython=0.29 pytest=6.2`. Then
  `setuptools==49.6.0`: numpy 1.19's `numpy.distutils` misbehaves under
  setuptools >= 60, and a pre-64 setuptools makes pip use the legacy
  `setup.py develop` path, which is what puts the `.so` files in the source
  tree where the repo's tests import them from.

## Dataset defect worth reporting

The published `PASS_TO_PASS` for `django__django-14580` has 49 entries, but 9
are not test ids at all: they are docstring/comment fragments from the test
module, e.g. `Tests serializing a simple migration.`,
`An unbound method used within a class body can be serialized.`,
`#24155 - Tests ordering of imports.`. Only 40 are real ids. A harness that
treats `PASS_TO_PASS` as a list of test ids will report those 9 as errors. The
40 well-formed ids all pass at the base commit. `run_instance_tests.py`
separates and reports the junk instead of silently dropping it.

## What was not done here

No agent run. This machine is 1 vCPU / 2 GB with no Docker and no Ollama, so a
local 14B model cannot run. These scripts only establish that each instance
reaches a genuine failing `FAIL_TO_PASS` state, which is the precondition for
running the agent elsewhere.
