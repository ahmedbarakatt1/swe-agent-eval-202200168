#!/usr/bin/env bash
# Rebuild django__django-14580 at its base commit with an era-pinned Python,
# no Docker. Expected outcome at the base commit: the FAIL_TO_PASS test fails
# on the missing-import assertion.
#
#   base commit  36fa071d6ebd18a61c4d7f1b5c9d17106134bd44   (version 4.0)
#   python       3.10.12 (uv-managed)
#   observed     env build ~4 s; F2P 1 failed / 1; P2P 40 passed / 40
#
# Django test ids in the dataset are unittest style, "name (module.Class)";
# run_instance_tests.py converts them to runtests.py labels.
#
# Usage:  ROOT=/path/to/repo bash harness/setup/setup_django_14580.sh
set -euo pipefail

INSTANCE=django__django-14580
REPO_URL=https://github.com/django/django.git
BASE_SHA=36fa071d6ebd18a61c4d7f1b5c9d17106134bd44
PY_VERSION=3.10

ROOT=${ROOT:-$PWD}
WORKDIR=${WORKDIR:-$ROOT/work}
META=${META:-$ROOT/manifests/instance_tests}
DEST=$WORKDIR/$INSTANCE
PY=$DEST/.venv/bin/python

mkdir -p "$WORKDIR" "$DEST"
if [ ! -d "$DEST/.git" ]; then
  git -C "$DEST" init -q
  git -C "$DEST" fetch -q --depth 1 "$REPO_URL" "$BASE_SHA"
  git -C "$DEST" checkout -q FETCH_HEAD
fi
echo "$INSTANCE checked out at $(git -C "$DEST" rev-parse HEAD)"

uv venv --python "$PY_VERSION" "$DEST/.venv"
# setup.cfg carries the runtime dependencies (asgiref, pytz, sqlparse).
uv pip install --python "$PY" -e "$DEST"

git -C "$DEST" checkout -- .
git -C "$DEST" apply "$META/$INSTANCE.patch"
"$PY" -c "import django; print('django', django.__version__)"

python3 "$ROOT/harness/setup/run_instance_tests.py" \
  --instance "$INSTANCE" --repo-dir "$DEST" --python "$PY" \
  --meta "$META/$INSTANCE.json" --json-out "$WORKDIR/$INSTANCE.result.json"
