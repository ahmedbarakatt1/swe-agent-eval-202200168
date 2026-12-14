#!/usr/bin/env bash
# Rebuild matplotlib__matplotlib-25332 at its base commit with an era-pinned
# Python, no Docker. Expected outcome at the base commit: the FAIL_TO_PASS test
# fails with "TypeError: cannot pickle 'weakref.ReferenceType' object".
#
#   base commit  66ba515e671638971bd11a34cff12c107a437e0b   (version 3.7)
#   python       3.10.12 (uv-managed)
#   observed     env build ~50 s from an empty workdir (freetype built in-tree
#                via cmake, then the C++ ext); F2P 1 failed / 1; P2P 181 passed / 181
#
# Needs, beyond Python: gcc, g++, make, cmake, pkg-config, and network access
# for the freetype tarball (sourceforge, with savannah as fallback in
# setupext.py). matplotlib builds freetype itself; no system freetype headers
# are required.
#
# Usage:  ROOT=/path/to/repo bash harness/setup/setup_matplotlib_25332.sh
set -euo pipefail

INSTANCE=matplotlib__matplotlib-25332
REPO_URL=https://github.com/matplotlib/matplotlib.git
BASE_SHA=66ba515e671638971bd11a34cff12c107a437e0b
PY_VERSION=3.10
# setup.py is use_scm_version and the shallow clone has no tags.
export SETUPTOOLS_SCM_PRETEND_VERSION=3.7.0.dev0
export MPLBACKEND=Agg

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
uv pip install --python "$PY" \
  "setuptools==68.2.2" "setuptools-scm==8.0.4" wheel "pybind11==2.11.1" \
  "numpy==1.24.4" "contourpy>=1.0.1" "cycler>=0.10" "fonttools>=4.22.0" \
  "kiwisolver>=1.0.1" "packaging>=20.0" "pillow>=6.2.0" "pyparsing==3.0.9" \
  "python-dateutil>=2.7" certifi "pytest==7.4.4" pip

# --no-build-isolation so the pins above are the ones the build actually sees.
"$PY" -m pip install -e "$DEST" --no-build-isolation

# pyparsing must stay < 3.3: mpl 3.7 calls enablePackrat, pyparsing 3.3 turns
# that into a PyparsingDeprecationWarning, and tox.ini sets
# filterwarnings = error, so collection of test_pickle.py errors out.
uv pip install --python "$PY" "pyparsing==3.0.9"

git -C "$DEST" checkout -- .
git -C "$DEST" apply "$META/$INSTANCE.patch"
"$PY" -c "import matplotlib; print('matplotlib', matplotlib.__version__)"

python3 "$ROOT/harness/setup/run_instance_tests.py" \
  --instance "$INSTANCE" --repo-dir "$DEST" --python "$PY" \
  --meta "$META/$INSTANCE.json" --json-out "$WORKDIR/$INSTANCE.result.json"
