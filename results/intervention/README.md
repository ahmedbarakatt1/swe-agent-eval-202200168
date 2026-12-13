# results/intervention - the middleware condition

This directory is the after side of the Part 3 ablation: OpenHands talking to the proxy in
`intervention/ollama_tool_shim.py` on `:4011`, which forwards to Ollama and repairs the loop.

Run: `middle_arm`, the same four sqlglot instances, same model, same 420 s timeout.

Numbers: 0/4 applied, 0/4 resolved, mean agent time 274.6 s (23x the baseline), repaired tool calls
executed, one episode running to the full timeout. See `report/ablation_results.md`.

Raw artifacts, same situation as the baseline side:
https://www.kaggle.com/code/ahmadbarkat/notebook9129fe4f51 -> Version 1 -> Output ->
`harness_repo/runs/middle_arm/<instance>/` plus `shim_log.jsonl`, which records per-call
`http_status`, `latency_s`, `prompt_tokens`, `completion_tokens` and the tool name the shim
converted. Copy them into this directory to make the repository self-contained.

Note: the older scaffold-comparison runs (`fuzz1`, `fuzz2`, `strict1`, `batch`, `oneshot*`) are
pilot work from before the ablation and are not the intervention condition; they are described in
`results/README.md`.
