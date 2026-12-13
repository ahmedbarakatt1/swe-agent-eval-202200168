#!/usr/bin/env bash
# Rebuild scikit-learn__scikit-learn-13496 at its base commit, no Docker.
# Expected outcome at the base commit: the FAIL_TO_PASS test fails with
# "TypeError: __init__() got an unexpected keyword argument 'warm_start'".
#
#   base commit  3aefc834dce72e850bff48689bea3c7dff5f3fad   (version 0.21)
#   python       3.7.12 from conda-forge, NOT uv's 3.8+
#   observed     ~2.5 min from an empty workdir (conda-forge env ~1 min,
#                sklearn compile ~1.5 min); F2P 1 failed / 1; P2P 19 passed / 19
#
# Why not Python 3.8: sklearn 0.21 vendors joblib 0.13 with cloudpickle 0.6,
# whose _make_cell_set_template_code builds types.CodeType with the pre-3.8
# argument order. On 3.8 `import sklearn` dies with
# "TypeError: an integer is required (got type bytes)" before any test runs.
# uv has no CPython 3.7, so the interpreter comes from conda-forge.
#
# Usage:  ROOT=/path/to/repo bash harness/setup/setup_sklearn_13496.sh
set -euo pipefail

INSTANCE=scikit-learn__scikit-learn-13496
REPO_URL=https://github.com/scikit-learn/scikit-learn.git
BASE_SHA=3aefc834dce72e850bff48689bea3c7dff5f3fad

ROOT=${ROOT:-$PWD}
WORKDIR=${WORKDIR:-$ROOT/work}
META=${META:-$ROOT/manifests/instance_tests}
DEST=$WORKDIR/$INSTANCE
MAMBA_ROOT_PREFIX=${MAMBA_ROOT_PREFIX:-$WORKDIR/mamba}
ENVDIR=$MAMBA_ROOT_PREFIX/py37
PY=$ENVDIR/bin/python

export MAMBA_ROOT_PREFIX

mkdir -p "$WORKDIR" "$DEST"
if [ ! -x "$WORKDIR/bin/micromamba" ]; then
  curl -sSL https://micro.mamba.pm/api/micromamba/linux-64/latest -o "$WORKDIR/mm.tar.bz2"
  tar -xjf "$WORKDIR/mm.tar.bz2" -C "$WORKDIR" bin/micromamba
fi
MAMBA=$WORKDIR/bin/micromamba

if [ ! -x "$PY" ]; then
  "$MAMBA" create -y -p "$ENVDIR" -c conda-forge \
    python=3.7 "numpy=1.19" "scipy=1.4" "cython=0.29" "pytest=6.2" pip
fi

if [ ! -d "$DEST/.git" ]; then
  git -C "$DEST" init -q
  git -C "$DEST" fetch -q --depth 1 "$REPO_URL" "$BASE_SHA"
  git -C "$DEST" checkout -q FETCH_HEAD
fi
echo "$INSTANCE checked out at $(git -C "$DEST" rev-parse HEAD)"

# setuptools 49.6 on purpose: numpy.distutils in numpy 1.19 misbehaves under
# setuptools >= 60, and a pre-64 setuptools makes pip fall back to the legacy
# `setup.py develop` editable path, which is what puts the .so files in the
# source tree where the repo's own tests import them from.
"$PY" -m pip install -q "setuptools==49.6.0"
"$PY" -m pip install -e "$DEST" --no-build-isolation

git -C "$DEST" checkout -- .
git -C "$DEST" apply "$META/$INSTANCE.patch"
"$PY" -c "import sklearn; print('sklearn', sklearn.__version__)"

python3 "$ROOT/harness/setup/run_instance_tests.py" \
  --instance "$INSTANCE" --repo-dir "$DEST" --python "$PY" \
  --meta "$META/$INSTANCE.json" --json-out "$WORKDIR/$INSTANCE.result.json"
