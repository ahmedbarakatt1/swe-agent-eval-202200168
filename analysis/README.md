# Auditing the study

From the repository root run `python -B -X utf8 analysis/parse_trajectories.py --check`. Only the standard library is needed. `--write` regenerates the six derived outputs from verified originals, not the raw results. `--seal` was used once at release, refuses an existing file, and is **not** a repair command. Compare files against the credited Git revision; a local digest list is an integrity check, not a trusted timestamp.

The entry point calls [study.py](../paired/study.py). [validate.py](../paired/validate.py) audits the first two arms; [replicate.py](../paired/replicate.py) adds the corrected arm. [layout.py](layout.py) verifies the rubric-facing copies. `paired/analysis/` is the earlier 32-episode snapshot; `paired/baseline-audit/` predates that. `legacy/` and the unscored diagnostics and controls are not included in the experimental denominators.

| File | Interpretation |
|---|---|
| `metrics.csv` | One row per arm × context × issue. `phase=intervention` is **inactive**; `phase=corrected` is the repaired implementation. |
| `failure_taxonomy.csv` | One row per unresolved attempt. `lines` are the automated symptom evidence. `review_lines` are physical one-based lines in `trajectory`. `action_indices` gives the cumulative action count at each cited line, not a new action for each observation. `reference` is relative to this directory. Use [clickable line references](../results/README.md) for every reviewed line. |
| `summary.json` | Context, track and overall summaries **within each arm**, plus a sensitivity analysis excluding Django and SymPy and paired descriptive changes. A null completion mean is undefined, not zero. |
| `paired_deltas.csv` | Corrected minus direct baseline for the identical task and context, including attempts without opportunities for hints. |
| `context_deltas.csv` | 32,768 minus 24,576 for the identical task and arm. Eight tasks repeat across contexts. Do not treat all rows as independent issues. |

## How to read a failure

`analyze.diagnostic` checks the grader first: policy rejection, application failure, test timeout or a nonempty candidate not verified. For empty patches it prioritizes no action, literal repetition, error observation, iteration limit, then termination. `shell_error_no_diff` is a symptom, not proof of a bad path. `decision.lookup_errors` matches observations to the issuing shell actions by ID, then checks the command prefix. This includes pipelines, not just failed file opens. `lookup_errors` counts those observations, not all shell errors. `eligible` counts subsequent relay requests aligned to such observations by message count. `limits` reads the SDK error code independently of classification. `length_calls` and `hint_calls` refer to 1-based HTTP request numbers, not event lines. Blank relay counts for the baseline mean no relay. A `length` finish need not indicate a full context window. The measurement interval is the conversation, not provisioning, preloading or independent grading.

`compare.py` joins the programmed labels with individual AI-assisted trace readings in `paired/review-*.tsv`. An interpretation identifies the most informative visible breakdown, e.g. a nonexistent path, broadening a query away from the defect, a syntactically invalid edit, premature finish, or running out of turns after finding the right module. These are hypotheses, not the agent's internal reasons. They are not a signed student review. To perform the manual part, read the issue, cited commands, adjacent observations, diff and verdict for **each** row; record your own label, reasoning and any disagreement separately. Do not edit the sealed originals. No test log is expected when source policy rejects a patch before testing.

Token counts are SDK totals, not estimates for missing usage. Even the provider and SDK response IDs use different formats. `proxy_link` expresses the strongest supported match and `usage_gap` is the receipt count minus SDK usage rows. `over_256` is based on the largest single SDK completion, not an episode sum. Rate denominators are explicit in `group` in `paired/study.py`.
