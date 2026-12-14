# SW403 | Can a failed search be recovered before the turn limit?

Ahmed Barakat · 202200168 · **Separate, post-tag experiment — interim evidence checkpoint, not a new submission.** The remote `v1.0-submission` at `6de45edd7240c768234d4185061b9d53936709b0` concerns a different Kaggle study. Only course staff can confirm acceptance, registration of SQLGlot and timing. `legacy/` preserves an earlier notebook snapshot and recovery; it is not the tagged tree. Do not combine them. The old Lite draw used an integer seed, the present one a string.

## What is available

- [Pre-run protocol](paired/PROTOCOL.md) · [deterministic draw](manifests/sample_benchmark.py) · [Lite issues](manifests/assigned_instances.json) · [SQLGlot issues and PRs](manifests/live_repo_manifest.json).
- [Direct baseline](paired/results/baseline/) and [first relay run](paired/results/intervention/): 16 first attempts each across 8 tasks and two windows. [Original analysis](paired/analysis/) and [selection record](paired/decision.json). Both scored 0/16. Thirteen baseline cases showed shell errors and no patch; 12 of those involved a failed lookup. Mean steps to successful completion are undefined.
- [Why the original relay never changed a request](intervention/README.md) · [corrected live diagnostic](paired/diagnostics/fixed/) · [separate rerun protocol](paired/REPLICATION.md). The 90 unchanged requests cannot measure the effect of the hint. An active-arm rerun is in progress; the final tables and paper are not in this checkpoint. Do not take the historical PDF for this study's report.
- [Agent and grader](paired/run_eval.py) · [isolation and test policy](paired/lab.py) · [controls](paired/controls/) · [reproduction guide](paired/REPRODUCE.md). OpenHands runs headlessly on the host, with shell actions and grading in separate, unprivileged offline Docker containers. Hidden tests enter only the grader. An empty patch, disallowed file or unfinished action is not a repair.

## Recheck the original study without running inference

From the repository root with CPython 3.12.13:

```bash
python -B -X utf8 paired/validate.py
python -B -X utf8 paired/decision.py --verify
python -B -X utf8 analysis/layout.py --setup-only
python -B -X utf8 paired/replicate.py --audit
```

The last command intentionally fails until all 16 corrected trials and nonzero activation are available. The three-arm analysis entry point also requires the final evidence inventory. The first 32 records pass structural validation with six completion-peak warnings over 256 tokens. Positive controls are not agent successes. Django aborted before 168 named checks and SymPy raised an exception rather than a named assertion failure; keep those control caveats explicit.

## Runtime fingerprint

Windows 11 build 26300, i5-10500H 2.50 GHz, 16,944,734,208 bytes OS-visible RAM, GTX 1650 4,096 MiB driver 610.60, Docker 27.3.1. OpenHands SDK 1.69.0, LiteLLM 1.108.3, Ollama 0.40.22. Qwen3-4B-Instruct-2507 Q4_K_M, seed 42, temperature 0, six turns, non-native tools. SDK request 256 output tokens; model default 512. SHA-256:

| Model | Digest |
|---|---|
| Upstream | `0edcdef34593eac1aa2be9c7d06c432dcf81945adca5eca2f27662c18f168ba0` |
| 24,576 | `340a19c54dfc27c4d5d62595d5024bc88f7aa31da350f5f56014998a60f07392` |
| 32,768 | `d74b904fb4c2f0826f093e6fb1220dbb0e388e02adebacf09201503cd04771f7` |

AI assistance: Hermes with OpenAI Codex for implementation, execution, analysis and writing; Claude assistance for review and documentation; Grok for independent checks. Local Qwen3 was the evaluated agent. Case readings are AI-assisted, not a claim of personal manual review. The student must verify the work, comply with the current course policy and explain the evidence independently.
