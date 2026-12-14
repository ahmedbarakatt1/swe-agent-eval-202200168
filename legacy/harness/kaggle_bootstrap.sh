#!/usr/bin/env bash
# Bring a fresh Kaggle notebook (GPU T4 x2, internet on) to the point where
# run_eval.py can run one issue end to end. Idempotent: safe to re-run.
set -euo pipefail

MODEL="${MODEL:-qwen2.5-coder:1.5b}"
REPO_ROOT="${REPO_ROOT:-/kaggle/working/swe-agent-eval-202200168}"

echo "[bootstrap] zstd + ollama"
if ! command -v zstd >/dev/null; then apt-get update -qq && apt-get install -y -qq zstd; fi
if ! command -v ollama >/dev/null; then curl -fsSL https://ollama.com/install.sh | sh; fi

if ! curl -s http://127.0.0.1:11434/api/tags >/dev/null; then
  nohup ollama serve >/tmp/ollama.log 2>&1 &
  for _ in $(seq 1 60); do
    curl -s http://127.0.0.1:11434/api/tags >/dev/null && break
    sleep 2
  done
fi

echo "[bootstrap] model ${MODEL}"
ollama pull "${MODEL}"
ollama list

echo "[bootstrap] openhands CLI (python 3.12 via uv)"
if ! command -v openhands >/dev/null; then
  curl -fsSL https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
  # the published CLI imports authlib without declaring it, so pull it in explicitly
  uv tool install openhands --python 3.12 --with authlib
  export PATH="$HOME/.local/bin:$PATH"
fi
openhands --version || true

echo "[bootstrap] stop the SDK sending reasoning/thinking params (Ollama rejects them)"
python "${REPO_ROOT:-/kaggle/working/swe-agent-eval-202200168}/harness/patch_openhands_no_thinking.py" || \
  python "$(dirname "$0")/patch_openhands_no_thinking.py" || true

echo "[bootstrap] done. next:"
echo "  cd ${REPO_ROOT} && python harness/run_eval.py --manifest manifests/live_repo_manifest.json --only sqlglot-9494 --keep-repos"
