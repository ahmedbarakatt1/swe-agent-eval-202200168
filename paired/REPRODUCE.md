# Reproducing the local paired experiment (`paired/`)

AI-assisted guide (Claude Sonnet 5.5 and Codex via Hermes; Grok review of the audit and queue). This is a post-tag experiment. See `PROTOCOL.md` for the pre-run design and `validate.py --partial` for the current evidence gaps. Never combine this study with Kaggle or Click scores.

## Read this first

- **Do not overwrite evidence.** To repeat inference, start from the repository root in Git Bash. Use `mkdir D:/sw403-replay` (a new directory) then `git archive HEAD paired manifests | tar -xf - -C D:/sw403-replay --exclude='paired/results' --exclude='paired/analysis' --exclude='paired/decision.json' --exclude='paired/decision.sha256'`. Replace `D:/SW403-paired` in the examples with that directory. Do not start a second queue while results are changing.
- **Registration and eligibility are not confirmed.** `PROTOCOL.md` says the student should confirm course eligibility and the claim independently; `../README_provenance.md` says to check registration, timing and tag policy with staff. Nothing in the repo confirms any of these.
- Reference machine: Windows 11 build 26300, Intel Core i5-10500H @ 2.50 GHz, 16,944,734,208 bytes of OS-visible RAM, GTX 1650 with 4,096 MiB (driver 610.60), Docker server 27.3.1. OpenHands and LiteLLM run on the host; shell commands run in Docker.

## What the study is (from `PROTOCOL.md`, `lab.py`, `run_eval.py`)

- Single factor: Qwen3-4B-Instruct-2507 Q4_K_M at 24,576 (`340a19c54dfc27c4d5d62595d5024bc88f7aa31da350f5f56014998a60f07392`) vs 32,768 (`d74b904fb4c2f0826f093e6fb1220dbb0e388e02adebacf09201503cd04771f7`). Temperature 0, seed 42, 6 turns, SDK request 256 output tokens (not an observed hard cap), prompt-based tool calls, one shell tool.
- 8 issues: 4 SWE-bench Lite (seed `"202200168"`, string) and 4 SQLGlot (`sqlglot-9494/9568/9584/9591`, issue-only prompts). 8 issues x 2 contexts x 2 phases = 32 cells. Order is defined by `lab.plan` / `validate.plan` (interleaved Lite/live, context order alternates per issue).
- Agent runs in an offline unprivileged Docker container (`--network=none --read-only --cap-drop=ALL`, uid 10001, tmpfs `/work`); a separate fresh container applies the withheld test patch and grades. Not the official SWE-bench harness.
- Phases: `baseline`, then `intervention` (one mitigation chosen after reviewing baseline).

## Prerequisites (host)

Windows, Git Bash, Docker Desktop with an `desktop-linux` context (hard-coded in `probe.DOCKER`), NVIDIA GPU + `nvidia-smi` (compose reserves 1 GPU; `check_ram.py` calls `nvidia-smi` and `ctypes.windll`, so it is Windows-only). `check_ram.safe()` thresholds: available RAM >= 2048 MiB, commit headroom >= 4096 MiB, free GPU >= 1536 MiB, free space on `C:` >= 8192 MiB. Protocol budget is a 4 GiB GPU.

Python must be **exactly 3.12.13** (`bootstrap.sample` asserts it; `validate` requires the recorded interpreter string to start with `3.12.13 `). `D:/SW403-lab/.venv/Scripts/python.exe` is 3.12.13 (checked).

```bash
cd D:/SW403-paired/paired
PY=D:/SW403-lab/.venv/Scripts/python.exe     # CPython 3.12.13 (checked)
$PY -V
```

## Environments

| Purpose | Spec | Notes |
|---|---|---|
| Runner | `requirements-win.lock` | OpenHands SDK 1.69.0, LiteLLM 1.108.3, DuckDB 1.4.3. All 136 pins match installed distributions. |
| Lite grader | `environment.txt` | SWE-bench 5.0.2. All 83 pins match the independent grader environment. |

```bash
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

## Data acquisition

1. **Lite parquet** at `$SW403_CACHE/lite.parquet` (default `D:/SW403-lab/inputs/lite.parquet`). Required SHA-256:
   `438e281d80587aa7be470896ce410557002fde02d2ceee3e099331d308f62dd3`.
   `bootstrap.py` checks this hash before sampling twice.
2. **SQLGlot mirror** at `$SW403_CACHE/sqlglot.git`. Needs all four parents and merges; `lab.source` and `lab.hidden` export trees and test patches independently.
3. **Docker images** (all runs use `--pull=never`, so pull/build first):
   - 4 Lite images: name from the parquet `image` column, pinned by digest in `pins.json`. List the refs offline:
     ```bash
     for file in controls/*/base/input.json; do awk -F '"' '/"ref":/ {print $4}' "$file"; done
     ```
     Then `docker --context desktop-linux pull <ref>` for each (network; not run).
   - `docker --context desktop-linux build -t sw403-click:grader-v3 - < Dockerfile`. The tag is a legacy name; the issues are SQLGlot. The Dockerfile matches the original recipe and installed history. Image ID `sha256:85b2b4dbfc1787e70a281087685020213ed9e14f634646e086c06ef4ee087334`. Apt repositories are not snapshot-pinned.
4. **Ollama + model**: compose service on `127.0.0.1:11439` (image pinned by digest; Ollama 0.40.22 was recorded in `config.json`).
   ```bash
   docker --context desktop-linux compose -f D:/SW403-paired/paired/docker-compose.yml up -d
   docker --context desktop-linux compose -f D:/SW403-paired/paired/docker-compose.yml exec -T ollama ollama pull qwen3:4b-instruct-2507-q4_K_M
   $PY -B -X utf8 instruct.py
   ```
   (Pull form adapted from the lab README; not run.) `instruct.py` requires the upstream digest `0edcdef34593eac1aa2be9c7d06c432dcf81945adca5eca2f27662c18f168ba0`, creates `sw403-instruct-24576:latest` and `sw403-instruct-32768:latest` from `Modelfile.instruct` / `Modelfile.instruct.32k`, and refuses to proceed if `instruct-models.json` digests differ. Whether a fresh Ollama volume recreates the pinned alias digests (`340a19c5...`, `d74b904f...`) is **unverified**; if not, `instruct.py` aborts and `validate` will reject.

## Offline checks (safe: no Docker, model or network; I ran items 1 and 2)

```bash
cd D:/SW403-paired/paired
$PY -B -X utf8 validate.py --partial        # JSON audit; exit 0 means no invalid records
$PY -B -X utf8 -m unittest test_validate    # 9 tests, passed when I ran it
$PY -B -X utf8 bootstrap.py                 # NOT run: re-derives the Lite draw; raises "Input drift" if it differs
$PY -B -X utf8 analyze.py [--show]          # read-only summary of completed episodes (not run)
```

`-B` avoids creating `__pycache__`. `validate.py` omits `--partial` -> exits 1 while any cell is missing. `analyze.py --write` refuses unless exactly 16 or 32 rows exist, then writes `paired/analysis/{metrics,failure_taxonomy}.csv` and `summary.json`.

`validate.py` pins SHA-256 of `assigned_instances.json`, `live_repo_manifest.json`, `pins.json`, `instruct-models.json`, `Modelfile.instruct*`, **`run_eval.py`, `lab.py`, `score.py`**, and of the four Lite control bundles. At my run all matched. Editing any of them (even line endings; `.gitattributes` is `** -text`) invalidates every episode. It also requires: one runtime (Python, Ollama version, SDK/LiteLLM versions) across all episodes; the same image ID per repo (Lite image IDs must equal those in `controls/*/base/input.json`); plan order with non-overlapping start times; system prompt hash; digest and `context_length` before and after each run.

## Running (not run by me)

Prerequisites: Ollama up with both aliases, Docker images present, `SW403_CACHE` set if the cache is elsewhere.

```bash
cd D:/SW403-paired/paired
$PY -B -X utf8 check_ram.py                  # preflight; exit nonzero if headroom low
$PY -B -X utf8 queue_runs.py baseline        # serial; skips cells with complete.json
```

- `queue_runs.py` unloads other models, waits for GPU/RAM headroom, then launches `run_eval.py baseline --limit N` from the repo root, one cell at a time, and halts on any error. It never retries.
- A directory without `complete.json` is a hard stop, not permission to repeat a started attempt. Admission waits for an extra 512 MiB before loading the SDK; if stopped before any folder exists, restore headroom and resume the same command.
- The second phase requires a complete baseline, decision and middleware. Never replace attempts or pool historical scores.

### Control grading (recorded; reruns are no-ops or need Docker)

- SQLGlot base/positive controls: `$PY -B -X utf8 lab.py` (skips existing `grade.json`; all 4 issues x {base, positive} already present; I read only 9494: base exit 1, positive exit 0).
- Lite controls: `$PY -B -X utf8 probe.py <instance_id>` writes under a **new** `paired/evidence/<id>/<timestamp>/`, not `controls/`; `validate` reads only `controls/`.
- `$PY -B -X utf8 -m unittest test_lab` starts real containers (needs Docker, images, caches); I did not run it.

## Pitfalls

- **Hidden couplings:** defaults `D:/SW403-lab/inputs` (cache), `D:/SW403-lab/.lite-check/Scripts/python.exe` (grader). Not self-contained; set `SW403_CACHE` and `SW403_GRADER`.
- **Unused/legacy files:** `Modelfile`, `Modelfile.32k` (base `qwen3:4b`, thinking model; only mounted by compose) and `direct_models.py` (reads `models.json`, which is absent). Only `api()`/`models()` from `direct_models.py` are used by the current path.
- **Do not regenerate manifests.** `bootstrap.py --live` needs network and `gh` auth, reads *current* GitHub issue text (may have been edited) and `../manifests/live_repo_manifest.json` (`tasks` key, an older file). It raises on any byte difference. Use committed `paired/live_repo_manifest.json`.
- **Context mismatch:** `run_eval.loaded()` rejects the run unless `/api/ps` shows the alias, digest and exact `context_length`. A busy Ollama with another model will fail admission.
- **Configured 256 output tokens vs 512 Modelfile `num_predict`:** `validate` already warns for `baseline/24576/sphinx-doc__sphinx-10451` (SDK completion peak 512 > 256). Valid but notable.
- **Line endings:** several files are CRLF (e.g. `requirements-win.lock`); `.gitattributes` disables conversion. Do not "normalize".
- **Git Bash paths:** pass `D:/...` forward-slash paths to native tools; Docker flags such as `--tmpfs=/work` can be mangled by MSYS path conversion if you edit commands (`MSYS_NO_PATHCONV=1` if you do).

## State and limitations

- For Django and SymPy the pristine affected suites exit zero. With withheld fixtures Django stops in system checks at `base/tests.log:102` and SymPy raises a TypeError on `exp` at `base/tests.log:188`. Known fixes pass all requested IDs; do not convert missing IDs into observed failures.
- Lite controls: only 2 of 4 are `verified` (seaborn-3190, sphinx-10451). `django__django-14672` and `sympy__sympy-21171` are `review_required`: for Django all 168 target IDs are `MISSING` at base; for SymPy the single target is `ERROR` rather than `FAILED` at base. `validate` still accepts them via pinned hashes. The "expected failing tests on base" precondition is therefore not strictly demonstrated for those two.
- Not verified here: that the Python lock installs; that `sw403-click:grader-v3` can be rebuilt identically; that pinned model alias digests recreate; Docker/GPU behavior; the HF URL's output beyond hash/columns match of the local file.
- SQLGlot issue text can suggest a solution (`PROTOCOL.md`). Short traces may not exercise either context window. Comparisons are within issue; track/order are confounded. Process-mode/Click/Kaggle numbers must not be pooled.
- 8 issues, 1 attempt each per cell: no statistical inference is supported, even if completed.
