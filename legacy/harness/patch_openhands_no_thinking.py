#!/usr/bin/env python3
"""Stop the OpenHands SDK from sending reasoning/thinking parameters.

Why: OpenHands SDK v1.21 decides whether a model supports `reasoning_effort` and
`extended_thinking_budget` through LiteLLM's model-feature table. For a local
Ollama model behind an OpenAI-compatible endpoint that table says yes, so the SDK
sends the parameters and Ollama rejects the whole request:

    LLMBadRequestError: litellm.BadRequestError: OpenAIException -
    "qwen2.5-coder:1.5b" does not support thinking

The conversation then dies before the agent takes a single action. This script
turns both branches off inside the installed SDK, idempotently, and records what
it changed. Re-run it after any `uv tool install openhands` upgrade.
"""
import pathlib
import shutil
import sys

TARGET = pathlib.Path(
    "/root/.local/share/uv/tools/openhands/lib/python3.12/site-packages/"
    "openhands/sdk/llm/options/chat_options.py"
)

EDITS = [
    ("    if supports_reasoning_effort:",
     "    if False:  # harness: local Ollama models reject reasoning_effort"),
    ("    if get_features(llm.model).supports_extended_thinking:",
     "    if False:  # harness: local Ollama models reject extended thinking"),
]


def main() -> int:
    if not TARGET.exists():
        print(f"not found: {TARGET}", file=sys.stderr)
        return 1
    backup = TARGET.with_suffix(".py.orig")
    if not backup.exists():
        shutil.copy2(TARGET, backup)
    src = TARGET.read_text()
    out = src
    changed = []
    for old, new in EDITS:
        if old in out:
            out = out.replace(old, new)
            changed.append(old.strip())
    if out != src:
        TARGET.write_text(out)
    print(f"patched={bool(changed)} edits={changed} backup={backup}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
