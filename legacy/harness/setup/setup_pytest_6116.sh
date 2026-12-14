#!/usr/bin/env bash
# Rebuild pytest-dev__pytest-6116 at its base commit with an era-pinned Python,
# no Docker. Expected outcome at the base commit: both FAIL_TO_PASS tests fail.
#
#   base commit  e670ff76cbad80108bde9bab616b66771b8653cf   (version 5.2)
#   python       3.8.20 (uv-managed)
#   observed     env build ~21 s; F2P 2 failed / 2; P2P 69 passed / 69
#
# Usage:  ROOT=/path/to/repo bash harness/setup/setup_pytest_6116.sh
set -euo pipefail

INSTANCE=pytest-dev__pytest-6116
REPO_URL=https://github.com/pytest-dev/pytest.git
BASE_SHA=e670ff76cbad80108bde9bab616b66771b8653cf
PY_VERSION=3.8
# The base commit carries no tags in a shallow clone, and setup.py is
# use_scm_version, so the version has to be supplied.
PRETEND_VERSION=5.2.0

ROOT=${ROOT:-$PWD}
WORKDIR=${WORKDIR:-$ROOT/work}
META=${META:-$ROOT/manifests/instance_tests}
DEST=$WORKDIR/$INSTANCE
PY=$DEST/.venv/bin/python

mkdir -p "$WORKDIR" "$DEST"
if [ ! -d "$DEST/.git" ]; then
  git -C "$DEST" init -q
  # Fetch by SHA straight from the URL: no remote has to be added, so this
  # also works on machines where git remotes are managed for you.
  git -C "$DEST" fetch -q --depth 1 "$REPO_URL" "$BASE_SHA"
  git -C "$DEST" checkout -q FETCH_HEAD
fi
echo "$INSTANCE checked out at $(git -C "$DEST" rev-parse HEAD)"

uv venv --python "$PY_VERSION" "$DEST/.venv"
# setuptools 68, not 59: setuptools 59 has no PEP 660 build_editable, and
# `uv pip install -e .` then fails with "no attribute 'build_editable'".
uv pip install --python "$PY" "setuptools==68.0.0" "setuptools-scm==6.4.2" wheel
SETUPTOOLS_SCM_PRETEND_VERSION=$PRETEND_VERSION \
  uv pip install --python "$PY" --no-build-isolation -e "$DEST"
# test-only dependencies (pytest's own suite uses hypothesis and mock)
uv pip install --python "$PY" "hypothesis>=3.56" mock

git -C "$DEST" checkout -- .
git -C "$DEST" apply "$META/$INSTANCE.patch"
"$PY" -c "import pytest; print('pytest', pytest.__version__)"

python3 "$ROOT/harness/setup/run_instance_tests.py" \
  --instance "$INSTANCE" --repo-dir "$DEST" --python "$PY" \
  --meta "$META/$INSTANCE.json" --json-out "$WORKDIR/$INSTANCE.result.json"
