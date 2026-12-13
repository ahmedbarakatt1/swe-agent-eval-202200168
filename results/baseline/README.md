# results/baseline - the no-middleware condition

This directory is the before side of the Part 3 ablation: OpenHands talking straight to Ollama at
`http://127.0.0.1:11434/v1`, with no proxy in the path.

Run: `base_arm`, four sqlglot instances, `qwen2.5-coder:14b`, agent timeout 420 s, temperature 0.

Numbers (see `report/ablation_results.md` for the table and `analysis/metrics.csv` for the row set):
0/4 applied, 0/4 resolved, mean agent time 11.8 s, and no action event in any trajectory - the CLI
ends the conversation at the model's first reply because that reply carries no `tool_calls`.

Raw artifacts live in the saved Kaggle version output, because a notebook cannot write into this
repository: https://www.kaggle.com/code/ahmadbarkat/notebook9129fe4f51 -> Version 1 -> Output ->
`harness_repo/runs/base_arm/<instance>/` (summary.json, candidate.patch, trajectory.jsonl,
pre_test.log, post_test.log). Copy them into this directory to make the repository self-contained.
