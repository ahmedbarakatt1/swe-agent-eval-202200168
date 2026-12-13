# swe-agent-eval-202200168

> **Post-tag experiment: [local paired study](paired/REPRODUCE.md).** This branch adds a separate OpenHands SDK experiment on a GTX 1650 with Qwen3-4B Instruct, 24,576 and 32,768 tokens. See [frozen design](paired/PROTOCOL.md), [inputs](paired/assigned_instances.json), [SQLGlot issues](paired/live_repo_manifest.json), [grader controls](paired/controls/), and [raw first attempts](paired/results/). Run `python -B -X utf8 paired/validate.py --partial` to see exactly which cases are present. The strict check omits `--partial`. The archived work below concerns a different experiment. No scores are pooled. The original `v1.0-submission` tag has not moved.

## Historical notebook experiment

SW403 assignment: empirical evaluation and one architectural extension of a local SWE agent.
Student: Ahmed Barakat, 202200168. Stack: OpenHands (headless CLI) + Ollama + LiteLLM-compatible
OpenAI endpoint, executed inside a Kaggle notebook with a free GPU.

## Hardware and software actually used
- Kaggle notebook, accelerator **GPU T4 x2** (2 x Tesla T4, 15,360 MiB each, driver 580.178.04);
  only one T4 is used by inference.
- 4 vCPU, 31 GB RAM, 20 GB auto-saved `/kaggle/working`, 12 h maximum session, 30 h GPU per week.
- Python 3.13.16 in the notebook. OpenHands runs as an isolated uv tool on a 3.12 toolchain, because
  the 3.13 wheel set is broken for this stack: `tree-sitter-languages` has no 3.13 wheel, and
  `openhands-ai` 1.x ships no `openhands` executable at all. The working install is
  `uv tool install openhands --python 3.12 --with authlib --with joserfc`, which gives
  **OpenHands CLI 1.16.0** on **SDK 1.21.0**; `authlib` and `joserfc` are needed because the SDK
  imports `authlib` at module load and does not declare it. Do **not** use `openhands-ai==0.40.0`:
  it pins `daytona-sdk==0.18.1`, whose client no longer exports `WorkspaceState`, so every
  invocation dies at import.
- Ollama installed with the official installer inside the session
  (`curl -fsSL https://ollama.com/install.sh | sh`, which needs `zstd` from apt). The model digest
  below is the part every result depends on; the installer's build string is printed by
  `ollama --version` in the run log rather than pinned here.
- Docker: **not used** - the Kaggle notebook container cannot start a Docker daemon, so the harness
  ran with `RUNTIME=process`. See "Threat to validity: no Docker sandbox on Kaggle".
- Model used for every recorded episode: **qwen2.5-coder:14b**, digest
  **9ec8897f747e** (9.0 GB). Contrast model for the model-architecture comparison:
  **devstral:24b**, digest **9bd74193e939** (14 GB). `qwen2.5-coder:1.5b` (digest
  **d7372fd82851**) was only used for the initial environment smoke test, not for any result
  in `results/`.

## Exact commands
```bash
# 1. inference server
apt-get update -qq && apt-get install -y -qq zstd     # the ollama installer needs zstd
curl -fsSL https://ollama.com/install.sh | sh
ollama serve &                                        # no systemd inside the container
ollama pull qwen2.5-coder:14b

# 2. agent CLI
curl -fsSL https://astral.sh/uv/install.sh | sh
uv tool install openhands --python 3.12 --with authlib --with joserfc   # CLI 1.16.0 on SDK 1.21.0

# 3. one issue end to end
python harness/run_eval.py --manifest manifests/live_repo_manifest.json --only sqlglot-9494
```
`harness/kaggle_bootstrap.sh` runs steps 1 and 2 idempotently.

OpenHands reads the model from its own settings file; environment variables only apply when the CLI
is started with `--override-with-envs`. The harness always passes it, with:
`LLM_MODEL=openai/qwen2.5-coder:14b`, `LLM_BASE_URL=http://127.0.0.1:11434/v1`, `LLM_API_KEY=ollama`.

## Repository layout
```
manifests/     live_repo_manifest.json (4 sqlglot issues), swebench_lite_manifest.json (seed 202200168)
harness/       run_eval.py (orchestrator), kaggle_bootstrap.sh, trajectory.py, sample_swebench.py
analysis/      failure_taxonomy.md, per-run classification output
intervention/  the single architectural change and its patch
results/       baseline/ and intervention/ run artifacts (trajectories, patches, logs, summaries)
report/        report.md, exported report.pdf
```

## Measured numbers from the environment check
| step | measurement |
|---|---|
| ollama install (with zstd) | 12.0 s |
| server answering `/api/tags` | 14.1 s after launch |
| `ollama pull qwen2.5-coder:14b` | 6.7 s |
| cold model load | 52.0 s (one-time CUDA kernel compile) |
| first generation, 16 tokens | 133.3 s wall |
| warm generation, 128 tokens | 0.9-1.0 s = **134-142 tok/s** |
| OpenAI-compatible `/v1/chat/completions` | returns a valid `chat.completion` |

## Threat to validity: no Docker sandbox on Kaggle
The brief asks for the agent to run inside an isolated Docker sandbox. A Kaggle notebook is already a
container and cannot start a Docker daemon (verified inside the notebook: no `docker` binary and no
`/var/run/docker.sock`), so Docker-in-Docker is impossible there. Every run in this repository
therefore uses OpenHands' process sandbox (`RUNTIME=process`), which has no isolation from the
notebook container itself. Consequences that must be stated in the report:
- Action isolation is weaker than the Docker sandbox the brief describes; a runaway command can touch
  the whole notebook filesystem.
- Filesystem state can leak between tasks unless each task is cloned fresh, which `run_eval.py` does.
- Absolute timings include notebook overhead; comparisons are valid within this environment only.
