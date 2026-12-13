# Token totals for the middleware arm

Source: `shim_log.jsonl` (45,075 bytes) in the saved output of
https://www.kaggle.com/code/ahmadbarkat/notebook9129fe4f51, version 1 (the two-arm ablation run,
2026-12-13, 26m 60s, GPU T4 x2). Read by the audit notebook
https://www.kaggle.com/code/ahmadbarkat/sw403-token-audit, which attached that version output as
input and summed the three fields the shim records per request.

Every number below is a sum over the `done` records in that log. Nothing is estimated.

| field | value |
|---|---|
| requests logged (`recv` / `done`) | 71 / 71 |
| requests carrying token counts | 71 |
| prompt tokens | 1,848,295 |
| completion tokens | 6,383 |
| total tokens | 1,854,678 |
| mean prompt tokens per request | 26,032.3 |
| mean completion tokens per request | 89.9 |
| mean shim latency | 11.70 s (max 169.15 s) |
| first-to-last `done` timestamp | 1,010 s |
| responses with a converted tool call | 33 of 71 (terminal 16, file_editor 12, task_tracker 4, TaskTrackerAction 1) |
| responses with no tool call | 38 |
| finish reason | `stop` in all 71 |

Why this is the middleware arm and nothing else: the log holds 71 responses inside a 1,010 s window,
and the four `middle_arm` episodes together took 1,098.2 s of agent time. `base_arm` never went
through the shim (it talks to Ollama on port 11434 directly), so no base-arm requests can be in this
file.

Per episode: not attributable. The shim records one line per request with a timestamp but no
instance id, and the harness prints per-instance markers without timestamps, so splitting the 71
requests across the four instances would be a guess. The table is therefore per arm.

Note on the ratio: prompt tokens dominate because every turn resends the whole conversation, and
completion tokens are small because the model answers with one short JSON tool call per turn
(mean 90 tokens). That is the mechanism behind the 23x wall-clock increase: the middleware keeps the
loop alive, and the loop pays for a full context re-read on every step.
