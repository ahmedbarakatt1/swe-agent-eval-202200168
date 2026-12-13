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

## Docker sandbox check outside Kaggle (GitHub Codespaces, 13 Dec 2026)
The Kaggle notebook cannot run a Docker daemon, so the compose stack in `harness/` was verified
separately in a GitHub Codespace on the same student account (2-core, US West, name
`potential-palm-tree-v45x9xg69pxcw6g9`, free tier, no payment method attached).
- Docker 29.9.2-2 inside the Codespace; `hello-world` runs; `docker compose config -q` passes.
- `docker compose -f harness/docker-compose.yml up -d` brings up all four services: `ollama`
  (0.40.22), `litellm`, `shim` (built from `harness/Dockerfile.shim`) and `openhands` (0.20,
  Uvicorn on :3000). LiteLLM refuses to start without `LITELLM_MASTER_KEY`, which the compose
  file now sets and OpenHands reuses as `LLM_API_KEY`.
- Container smoke test: one real completion through the compose network (LiteLLM -> Ollama,
  model `qwen2.5-coder:0.5b`) returned a valid `chat.completion` with `finish_reason` `stop` and
  the text `SMOKE OK` (5 completion tokens, 42 total). This is a wiring test with a small model
  only: every measured episode in `results/` was produced with `qwen2.5-coder:14b` on the Kaggle
  T4 GPU, and the 14B model was never pulled into the Codespace.
- The OpenHands registry host `docker.all-hands.dev` does not resolve from the Codespace, so the
  identical `openhands:0.20` image was pulled from its ghcr.io mirror
  (`ghcr.io/all-hands-ai/openhands:0.20`, 3.28 GB) and tagged locally as
  `docker.all-hands.dev/all-hands-ai/openhands:0.20`. The compose file is unchanged.

## Docker sandbox run: not possible on this Codespace (13 Dec 2026)
The sandboxed path could not be exercised here. Two limits, both measured, both on the free tier.
- The OpenHands runtime image `docker.all-hands.dev/all-hands-ai/runtime:0.20-nikolaik` is published
  at `ghcr.io/all-hands-ai/runtime:0.20-nikolaik`: 26 layers, 1.95 GB compressed, and it extracts to
  **7.41 GB** on disk. This Codespace has 4.1 GB free with the full stack running, and 6.4 GB free
  after removing the LiteLLM image (2.47 GB), so the image is bigger than everything that can be
  freed without deleting the OpenHands or Ollama images. It was pulled anyway to measure it: the
  pull completed and left the disk at 0 bytes free, so no sandbox container could then be started.
  The image was removed again and the four-service stack was restored.
- The larger Codespace machine type that would have given a 64 GB disk is not offered on this
  account. The machine-type dialog lists only 2-core (8 GB RAM, 32 GB) and 4-core (16 GB RAM,
  32 GB), so the disk cannot be grown on the free tier.
- Consequence: no agent episode was run inside the Docker sandbox. The measured evidence in this
  repository stays the process-runtime episodes on Kaggle (qwen2.5-coder:14b on a T4 GPU), and the
  container evidence is the wiring test above: four services up, one completion through LiteLLM ->
  Ollama with qwen2.5-coder:0.5b.
- To run the sandboxed path as the brief describes, use a machine with Docker and about 25 GB of
  free disk: `docker compose -f harness/docker-compose.yml up -d`, pull the 14B model, and run the
  harness with `RUNTIME=docker`.
