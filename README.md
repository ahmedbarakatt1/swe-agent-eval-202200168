# swe-agent-eval-202200168

SW403 assignment: empirical evaluation and one architectural extension of a local SWE agent.
Student: Ahmed Barakat, 202200168. Stack: OpenHands (headless CLI) + Ollama + LiteLLM-compatible
OpenAI endpoint, executed inside a Kaggle notebook with a free GPU.

## Hardware and software actually used
- Kaggle notebook, accelerator **GPU T4 x2** (2 x Tesla T4, 15,360 MiB each, driver 580.178.04);
  only one T4 is used by inference.
- 4 vCPU, 31 GB RAM, 20 GB auto-saved `/kaggle/working`, 12 h maximum session, 30 h GPU per week.
- Python 3.13.16 in the notebook; OpenHands installed with `uv tool install openhands --python 3.12`.
- Ollama 0.40.22. Model used for every recorded episode: **qwen2.5-coder:14b**, digest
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
uv tool install openhands --python 3.12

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
