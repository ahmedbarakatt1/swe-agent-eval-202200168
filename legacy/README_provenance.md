# Ablation artifacts for the paper's tag

Four files, nothing else:

- `results/episodes.json` - all 22 recorded episodes, including the eight ablation rows (`base_arm` 4, `middle_arm` 4).
- `results/summaries/base_arm.json` - the four `base_arm` episodes in the same shape as the other run summaries.
- `results/summaries/middle_arm.json` - the same for `middle_arm`.
- this file.

Provenance, stated plainly: the two arm summaries are re-serialised from the rows the ablation notebook
printed out of `runs/<arm>/summary.json`. They are not re-measured and no value was edited. The original
`runs/base_arm/summary.json`, `runs/middle_arm/summary.json`, the per-instance logs and trajectories, and
`shim_log.jsonl` remain in the saved version output:

  https://www.kaggle.com/code/ahmadbarkat/notebook9129fe4f51  (version 1, run 2026-12-13, 26m 60s, GPU T4 x2)

Numbers, for a reader who wants them without opening the JSON:

| arm | episodes | action events | patches applied | resolved | mean agent s |
|---|---|---|---|---|---|
| base_arm | 4 | 0 | 0/4 | 0/4 | 11.8 |
| middle_arm | 4 | 4 | 0/4 | 0/4 | 274.6 |

Not included: token totals. `intervention/ollama_tool_shim.py` does log `prompt_tokens`,
`completion_tokens` and `total_tokens` per request (from the OpenAI `usage` block or Ollama's
`prompt_eval_count` / `eval_count`), and `shim_log.jsonl` (45.08 kB) is in the version output, but the
aggregate has not been read yet.
