# Reproducing the paired study

There are two different operations: **checking the recorded evidence** (fast, offline) and **running new inference** (requires a dedicated Windows/Docker/GPU environment). Nothing here replaces the original course tag. For hardware, software and model fingerprints see the root [README](../README.md). For the order of decisions read [PROTOCOL](PROTOCOL.md), [the recorded choice](decision.json) and [REPLICATION](REPLICATION.md). Do not mix the Kaggle, Click or synthetic records into these outcomes.

## 1. Verify this release

Run from the repository root, ideally in a clean checkout with byte conversion disabled. Use CPython 3.12.13. These commands need neither Docker nor network access:

```bash
python -B -X utf8 paired/validate.py
python -B -X utf8 paired/decision.py --verify
python -B -X utf8 paired/replicate.py --audit
python -B -X utf8 analysis/parse_trajectories.py --check
python -B -X utf8 analysis/recovery.py
```

The first validator covers **only** the original direct and inactive arms. The next checks pin selection to the baseline, check the corrected arm, require actual exposure and compare the evidence tree, mirrors and derived tables. Matching SHA-256 values indicate consistency with the Git revision, not a trusted timestamp. `--write` on the two analysis entry points regenerates **derived** outputs only. Never use `--seal` to repair a changed checkout. The [analysis guide](../analysis/README.md) explains resolution, action counts, timing and missing token records. To rebuild the IEEE PDF in `report/` use `tectonic --untrusted report.tex` (0.17.0, with IEEEtran available); building on a new machine may download TeX assets.

For independent tests with the pinned inputs and images below, run from the original repository root, not a blank replay folder:

```bash
"$PY" -B -X utf8 -m unittest discover -s paired
"$PY" -B -X utf8 analysis/test_path_probe.py
"$PY" -B -X utf8 analysis/path_probe.py --check
"$PY" -B -X utf8 analysis/reference_paths.py
```

`test_lab` launches real isolated containers. The path check uses only the bare Git mirror. Reference-key regeneration additionally needs DuckDB and the pinned parquet. The latter is a retrospective check, not an input to the experiments.

## 2. Prepare a **new** inference tree

On a separate, idle Windows host use Git Bash with GNU tar, Git, uv, curl, Docker Desktop `desktop-linux`, GPU pass-through and `nvidia-smi`. Reserve port `127.0.0.1:11439` for this study alone. The original 4 GiB GPU was partially offloaded. The headless OpenHands SDK and LiteLLM run on the host, the model in Docker, and agent shell and grader in separate offline Docker sandboxes. No Docker socket or host directory is mounted into either sandbox. Do not run two queues or change models while a queue is live.

From a Git clone of the **supplement** choose a new path, not the checkout containing the observations. Use the following in one shell; stop on any error. Inputs, control bundles and diagnostic receipts are retained. The commands exclude the scored output, derived snapshots and seals so a new run cannot accidentally count old scores.

```bash
set -eo pipefail
mkdir D:/sw403-replay
git -c core.autocrlf=false archive HEAD paired manifests harness | tar --exclude='paired/results' --exclude='paired/replication/results' --exclude='paired/analysis' --exclude='paired/baseline-audit' --exclude='paired/decision.json' --exclude='paired/decision.sha256' --exclude='paired/evidence-sha256.json' -xf - -C D:/sw403-replay
cd D:/sw403-replay/paired
export MSYS_NO_PATHCONV=1 SW403_CACHE=D:/sw403-replay/inputs SW403_GRADER=D:/sw403-replay/grader/Scripts/python.exe
mkdir "$SW403_CACHE"
uv venv --python 3.12.13 D:/sw403-replay/runner
uv venv --python 3.12.13 D:/sw403-replay/grader
PY=D:/sw403-replay/runner/Scripts/python.exe
uv pip install --python "$PY" -r requirements-win.lock
uv pip install --python "$SW403_GRADER" -r environment.txt
curl -fLsS https://huggingface.co/datasets/SWE-bench/SWE-bench_Lite/resolve/b0dde1093fe417d83b7184254edf8199c1f0dff5/data/test-00000-of-00001.parquet -o "$SW403_CACHE/lite.parquet"
git -c core.autocrlf=false clone --bare --single-branch --branch main https://github.com/tobymao/sqlglot.git "$SW403_CACHE/sqlglot.git"
"$PY" -B -X utf8 bootstrap.py
```

The two lock files describe separate environments: OpenHands SDK 1.69.0, LiteLLM 1.108.3 and DuckDB 1.4.3 for the runner; SWE-bench 5.0.2 for Lite scoring. The runner checks parquet SHA-256 `438e281d80587aa7be470896ce410557002fde02d2ceee3e099331d308f62dd3`, sorts the 300 unique test instances and samples twice with the string seed `"202200168"`. Use the frozen SQLGlot issue bodies, four parents and four merges, not `bootstrap.py --live` (which requires current GitHub data and authentication). The historical `sw403-click` image name is not the live repository identity.

```bash
for file in controls/*/base/input.json; do
  ref=$(awk -F '"' '/"ref":/ {print $4}' "$file")
  test -n "$ref" && docker --context desktop-linux pull "$ref"
done
docker --context desktop-linux build -t sw403-click:grader-v3 - < Dockerfile
docker --context desktop-linux compose config -q
docker --context desktop-linux compose up -d
docker --context desktop-linux compose exec -T ollama ollama pull qwen3:4b-instruct-2507-q4_K_M
"$PY" -B -X utf8 instruct.py
```

The evaluated aliases come from `Modelfile.instruct` and `Modelfile.instruct.32k` (copies in `harness/`), **not** the older `paired/Modelfile*` without `instruct`. Confirm the model and alias digests in `instruct-models.json` and the runtime allocation in `/api/ps`. The original SQLGlot image ID was `sha256:85b2b4dbfc1787e70a281087685020213ed9e14f634646e086c06ef4ee087334`. Apt sources are not snapshotted. Exact clean-machine rebuild of images and model aliases is not guaranteed. Report drift; never relax validation to make it pass.

## 3. Run serially and preserve failures

```bash
"$PY" -B -X utf8 check_ram.py
"$PY" -B -X utf8 -u queue_runs.py baseline
"$PY" -B -X utf8 decision.py
"$PY" -B -X utf8 -u queue_runs.py intervention
"$PY" -B -X utf8 validate.py
"$PY" -B -X utf8 probe_wire.py D:/sw403-replay/check-fixed --corrected
"$PY" -B -X utf8 -u replicate.py --run
"$PY" -B -X utf8 replicate.py --audit
```

`check_ram` is Windows-only: minimum 2048 MiB available RAM, 4096 MiB commit headroom, 1536 MiB free GPU and 8192 MiB free C: space for a cold start. Admission reserves another 512 MiB for SDK startup and can wait after unloading an experimental alias. On preflight failure before a folder exists, restore headroom and reissue the same phase. Existing complete attempts are skipped; **an incomplete evidence folder stops the queue**. Never replace a started attempt. The decision gate requires the same dominant baseline symptom; if not met, stop and document the difference. The active diagnostic requires `[false,true]` on its two requests. The archived failed relay and corrected live probe stay under `diagnostics/`. The replication checks their digests/trigger consistency; verify your new probe separately. The original 256-token **request** was not a hard cap. Do not change it just for one arm.

For fresh runs generate your own classifications and derived tables; do not attach the archived review TSVs to new traces. The release checker intentionally verifies one study, not arbitrary future scores. The original recorded controls are part of its pinned inputs. `lab.py` skips completed SQLGlot controls; `probe.py <instance_id>` writes separate Lite controls under `evidence/`. Run new controls in isolation, never over the archived originals. A zero exit on a known fix is not an agent success. Sphinx and seaborn have named base failures. Django stops before the 168 named cases; SymPy reports a target error rather than FAILED. Both have passing pristine suites and passing known fixes. Their strict control status remains `review_required`.
