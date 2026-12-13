# Part 3 - ablation: no middleware vs proxy middleware

Same four instances, same model (`qwen2.5-coder:14b`, digest `9ec8897f747e`), same agent timeout
(420 s per instance), same harness, run back to back in one headless Kaggle run on GPU T4 x2.

Raw artifacts: Kaggle notebook `notebook9129fe4f51`, Version 1, Output tab
(https://www.kaggle.com/code/ahmadbarkat/notebook9129fe4f51). The output files hold
`harness_repo/runs/base_arm/` and `harness_repo/runs/middle_arm/` (per-instance `summary.json`,
`candidate.patch`, `trajectory.jsonl`, `pre_test.log`, `post_test.log`) plus `shim_log.jsonl`.

## Baseline arm - OpenHands -> Ollama, no middleware (`base_arm`)

| instance | patch_bytes | post_test_exit | resolved | agent_seconds | trajectory_bytes |
|---|---|---|---|---|---|
| sqlglot-9494 | 0 | 1 | no | 11.9 | 165,635 |
| sqlglot-9591 | 0 | 1 | no | 11.6 | 167,094 |
| sqlglot-9568 | 0 | 1 | no | 11.9 | 166,027 |
| sqlglot-9584 | 0 | 1 | no | 11.9 | 165,291 |

Applied 0/4, resolved 0/4, mean agent time 11.8 s. The trajectory contains the prompt, the tool
schema dump and the CLI's goodbye: no action event at all. Without the middleware the model's first
reply carries no native `tool_calls` entry, so OpenHands ends the conversation.

## Intervention arm - OpenHands -> shim -> Ollama (`middle_arm`)

| instance | patch_bytes | post_test_exit | resolved | agent_seconds | trajectory_bytes |
|---|---|---|---|---|---|
| sqlglot-9494 | 0 | 1 | no | 420.1 (timeout) | 97,323 |
| sqlglot-9591 | 0 | 1 | no | 251.9 | 38,824 |
| sqlglot-9568 | 0 | 1 | no | 233.4 | 65,555 |
| sqlglot-9584 | 0 | 1 | no | 192.8 | 59,516 |

Applied 0/4, resolved 0/4, mean agent time 274.6 s (23x the baseline).

## What the middleware actually does

The shim sits between OpenHands and Ollama and repairs the loop:

- It strips request fields the model cannot honour. OpenHands 1.16.0 sends `reasoning_effort` on
  every request and Ollama rejects the whole call for a model with no thinking mode:
  `400 {"error":{"message":"\"qwen2.5-coder:14b\" does not support thinking"}}`. That single field
  was why every middleware call returned in 90 ms with no usage block.
- It parses a JSON tool call written as text out of the model's reply and re-emits it as a real
  OpenAI `tool_calls` entry, so OpenHands executes it instead of ending the episode.
- It appends an output contract to the system message.
- It logs every request and response: model in/out, dropped fields, HTTP status, error body,
  latency, and prompt/completion tokens taken from Ollama's `prompt_eval_count` / `eval_count`
  (the OpenAI `usage` block is absent on this stack).

A logged call from the working middleware, for the record:
`http_status 200, latency_s 10.7, prompt_tokens 1597, completion_tokens 173, total_tokens 1770,
converted "StateSummary"`.

## Reading of the result

The intervention changes the agent loop by an order of magnitude: episodes that ended after 11.8 s
with no action now run for 193-420 s with repaired tool calls executed, one of them to the full
timeout. It does not change the outcome on this model and budget: no instance produces a patch, so
the resolved rate is 0/4 in both arms.

That is the honest delta: **steps and wall-clock change; resolved rate does not**, within a 420 s
per-instance budget on a 14B model on a T4.

## Caveats

- `sqlglot-9494` in the intervention arm hit the 420 s cap, so its 420.1 s is a timeout, not a
  natural finish.
- The token aggregate for the arm is in `shim_log.jsonl` in the version output; per-call counters
  are recorded there for every request.
- Both arms share the no-Docker limitation: `RUNTIME=process` in a Kaggle container, not the
  per-task container the published harness expects.
