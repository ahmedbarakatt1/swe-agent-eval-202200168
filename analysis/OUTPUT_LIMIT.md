# Why a 256-token request can produce a longer answer

This is a compatibility audit, **not a new treatment**. The recorded setting remains unchanged in all scored runs.

1. `paired/run_eval.py` sets `max_output_tokens=256`. The proxy logs `max_completion_tokens: 256` and `max_tokens: null` (null here can also mean absence). Example: [the first unaltered diagnostic request](../paired/diagnostics/fixed/proxy.jsonl#L1). Direct baseline requests were not intercepted; do not assert their HTTP fields from the proxy logs.
2. [Ollama v0.40.22 ChatCompletionRequest, lines 120–141](https://github.com/ollama/ollama/blob/v0.40.22/openai/openai.go#L120-L141) defines `max_tokens`, not `max_completion_tokens`. [FromChatRequest, lines 762–764](https://github.com/ollama/ollama/blob/v0.40.22/openai/openai.go#L762-L764) maps `MaxTokens` to `num_predict` only when non-nil. SHA-256 of the inspected raw Go file: `b51441e95450e4a9c332d0aeab834194f819403b1fb6163bdd752ac0bf02320c`.
3. Both [24K](../harness/Modelfile) and [32K](../harness/Modelfile.32k) model configurations specify `num_predict 512`. This is a plausible mechanism for the observed SDK peaks above 256. It does not prove the exact server-side generation settings for each episode. A response ending for `length` is not by itself evidence that the input window filled.

## Local transport check

After all scored episodes ended, two synthetic requests to `/v1/chat/completions` used the same 24,576 alias, temperature, seed and prompt. Only the limit field name differed. With `max_completion_tokens: 8` the model generated 111 tokens (`stop`); with `max_tokens: 8` it generated 8 (`length`). Both used 31 prompt tokens. [Full requests and responses](cap-probe.json) include the different prompt cache counts. To reproduce with the same alias and server, POST each `requests[].request` object unchanged as UTF-8 JSON to `http://127.0.0.1:11439/v1/chat/completions`. Inspect `usage.completion_tokens` and `choices[0].finish_reason`. This is a single unscored transport check, not proof of every baseline request's wire representation.

For a **future separate** experiment with this server, set `max_tokens` consistently in both arms, verify it on the actual endpoint and set the model default to the same limit. Never silently normalize only the treated arm or truncate saved outputs.
