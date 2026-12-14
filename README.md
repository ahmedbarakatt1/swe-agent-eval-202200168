# SW403 | Can a failed search be recovered before the turn limit?

Ahmed Barakat · 202200168 · **Completed supplemental experiment, separate from the frozen submission.** The remote `v1.0-submission` at `6de45edd7240c768234d4185061b9d53936709b0` concerns a different Kaggle study. Only course staff can confirm acceptance, registration of SQLGlot and timing. `legacy/` preserves an earlier notebook snapshot and recovery; it is not the tagged tree. Do not combine them. The old Lite draw used an integer seed, the present one a string.

**[IEEE report](report/report.pdf)** · [Run and verify](paired/REPRODUCE.md) · [All 48 trace readings](results/README.md) · [Failure taxonomy](analysis/failure_taxonomy.csv) · [Metrics](analysis/metrics.csv) · [Paired comparisons](analysis/paired_deltas.csv)

Failed searches accounted for a smaller share of shell commands in the corrected run, but no patch passed. The comparison is descriptive: the runs were sequential, not randomized. Each arm used the same eight issues at both 24,576 and 32,768 context tokens. The 48 records are not 48 independent problems.

| Condition | Pass@1 | Failed searches / shell commands | Nonempty diffs | Mean agent time |
|---|---:|---:|---:|---:|
| [Direct baseline](results/baseline/) | 0/16 | 42/85 (49.41%) | 2 | 124.08 s |
| [Inactive relay](results/inactive/) | 0/16 | 42/85 (49.41%) | 1 | 117.75 s |
| [Corrected relay](results/intervention/) | 0/16 | 37/94 (39.36%) | 4 | 166.03 s |

The corrected relay sent 33 hints in 13 attempts. Three of its four nonempty patches violated the source policy. The fourth reached pytest but failed collection. [Exploratory recovery analysis](analysis/README.md) separates reaching a relevant file from repairing it. The [offline filename probe](analysis/path_probe.json) was not part of the intervention.

## What is available

- [Pre-run protocol](paired/PROTOCOL.md) · [deterministic draw](manifests/sample_benchmark.py) · [Lite issues](manifests/assigned_instances.json) · [SQLGlot issues and PRs](manifests/live_repo_manifest.json).
- [Direct baseline](paired/results/baseline/) and [first relay run](paired/results/intervention/): 16 first attempts each across 8 tasks and two windows. [Original analysis](paired/analysis/) and [selection record](paired/decision.json). Both scored 0/16. Thirteen baseline cases showed shell errors and no patch; 12 of those involved a failed lookup. Mean steps to successful completion are undefined.
- [Why the original relay never changed a request](intervention/README.md) · [corrected live diagnostic](paired/diagnostics/fixed/) · [separate rerun protocol](paired/REPLICATION.md). The 90 unchanged requests cannot measure the effect of the hint. In `paired/` and the CSV phase names, `intervention` means the historical inactive arm and `corrected` means the [active replication](paired/replication/results/corrected/). In the submission-style `results/` mirror these are `inactive/` and `intervention/`, respectively.
- [Agent and grader](paired/run_eval.py) · [isolation and test policy](paired/lab.py) · [controls](paired/controls/) · [reproduction guide](paired/REPRODUCE.md). OpenHands runs headlessly on the host, with shell actions and grading in separate, unprivileged offline Docker containers. Hidden tests enter only the grader. An empty patch, disallowed file or unfinished action is not a repair.

## Recheck all three arms without running inference

From the repository root with CPython 3.12.13:

```bash
python -B -X utf8 paired/validate.py
python -B -X utf8 paired/decision.py --verify
python -B -X utf8 analysis/layout.py --setup-only
python -B -X utf8 paired/replicate.py --audit
python -B -X utf8 analysis/parse_trajectories.py --check
python -B -X utf8 analysis/recovery.py
```

The offline checks cover 32 original and 16 corrected trajectories, a [570-file SHA-256 inventory](paired/evidence-sha256.json), mirrored artifacts and regenerated metrics. Eleven episodes exceeded the requested output limit; see the [transport explanation and two-request probe](analysis/OUTPUT_LIMIT.md). One SDK usage entry is missing relative to HTTP receipts in each relay arm. Positive controls are not agent successes. Django aborted before 168 named checks and SymPy raised an exception rather than a named assertion failure. [Sensitivity results](analysis/summary.json) exclude both without changing Pass@1.

## Runtime fingerprint

Windows 11 build 26300, i5-10500H 2.50 GHz, 16,944,734,208 bytes OS-visible RAM, GTX 1650 4,096 MiB driver 610.60, Docker 27.3.1. OpenHands SDK 1.69.0, LiteLLM 1.108.3, Ollama 0.40.22. Qwen3-4B-Instruct-2507 Q4_K_M, seed 42, temperature 0, six turns, non-native tools. SDK request 256 output tokens; model default 512. SHA-256:

| Model | Digest |
|---|---|
| Upstream | `0edcdef34593eac1aa2be9c7d06c432dcf81945adca5eca2f27662c18f168ba0` |
| 24,576 | `340a19c54dfc27c4d5d62595d5024bc88f7aa31da350f5f56014998a60f07392` |
| 32,768 | `d74b904fb4c2f0826f093e6fb1220dbb0e388e02adebacf09201503cd04771f7` |

AI assistance: Hermes with OpenAI Codex for implementation, execution, analysis and writing; Claude assistance for review and documentation; Grok for independent checks; Gemini 4 Neon Extra High for suggestions on recovery measurement and a tracked-path workaround. Local Qwen3 was the evaluated agent. Case readings are AI-assisted, not a claim of personal manual review. The student must verify the work, comply with the current course policy and explain the evidence independently.
