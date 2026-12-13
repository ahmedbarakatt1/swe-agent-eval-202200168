# Baseline runs

One directory per run id, written by `harness/run_eval.py`:

```
baseline/<run-id>/
  summary.json              one row per task: pre/post test exit codes, patch size, files changed, resolved, timings
  <task-id>/
    prompt.txt              the exact task prompt handed to the agent
    clone.log, checkout.log
    pre_test.log            test run before the agent touched anything (must fail)
    trajectory.jsonl        raw OpenHands --headless --json event stream
    candidate.patch         git diff produced by the agent
    post_test.log           test run after the patch
```

Nothing in this directory is hand-written: every file is produced by a run.
