# Historical Kaggle evidence review • not the frozen submission

This note describes the historical recovery at `f586b04` only. Later independent local runs are in `paired/`; see `paired/REPRODUCE.md`.

This copy starts at `2260c2cc86c63eadff6391c84c6ddeb3204a9e1c`. The PDF, manifests, historical episode index and harness are preserved. This replay supersedes the *analysis* CSVs, not the measurements. No new model runs are claimed. Review the changes yourself before using them. The assignment requires your own work and disclosure of all tools: this local recovery, diagnostic code, tests and notes are AI-assisted (Hermes / OpenAI Codex, plus independent review). Do not submit these notes or code as your own work.

## Replay without a GPU or network

From this directory, using Python 3.12:

```text
python -B -X utf8 -m unittest discover -s analysis -p test_replay.py -v
python -B -X utf8 analysis/parse_trajectories.py
```

`results/kaggle-v1/manifest.json` maps the original Kaggle v1 file names to SHA-256 digests. Original run files are under `results/baseline/base_arm/` and `results/intervention/middle_arm/`. The source in the historical `results/summaries/` includes transcriptions; use the actual arm summaries instead. `results/episodes.json` is an index, not proof of a model response. The historical READMEs, report and narrative notes have not been silently rewritten.

## Checks to make in your own paper

- **Coverage:** the paper describes an empty manifest. `manifests/assigned_instances.json` contains four sampled IDs, not four executed episodes. The public sampler uses an integer seed. The separate Click lab used a string and drew different IDs. Never combine the samples.
- **Baseline:** inspect line 10 of each `base_arm/*/trajectory.jsonl`. A request error for unsupported thinking followed the user message. That is not a prose answer from the model. Request compatibility, tool conversion and the prompt changed together, so the observed difference cannot be attributed solely to tool-call repair.
- **Counting:** `steps` is the count of ActionEvent records in an intact recorded trace, not steps to successful completion. `observed_actions` also includes partial recordings. An action with a matching ObservationEvent is not necessarily successful. Tool conversions, action events and observations are different counts. Error lines are one-based physical lines. Exit 124 denotes the recorded timeout. `status=ok` describes harness bookkeeping, not success. See `analysis/failure_taxonomy.csv`.
- **Missing data:** blank means unavailable. Older batch files differ in length from the index; 9584 is excerpted and 9568 contains invalid JSON. Ten single-shot records have no trajectory here. The script does not assign the arm's token totals to individual issues. Agent seconds are wall-clock duration, not measured GPU utilization.
- **Protocol:** the original `harness/run_eval.py` applies the regression patch before the agent runs and reuses its working tree. Do not run this process-mode harness on a personal host. It is not an isolated Docker grader. Use fresh network-isolated checkouts for agent and evaluator, put hidden tests only in the evaluator, require the expected failing tests on the base, then independently apply and grade the candidate. Do not overwrite earlier run IDs. Verify real issue-only prompts, fixed model digest, context and iteration limits before collecting the missing controlled runs. None of those protocol deficiencies can be repaired retrospectively by CSV changes.

Check course registration, allowed timing and tag policy with staff. Preserve the originally submitted version. This review does not publish or submit anything.
