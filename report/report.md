# Empirical Evaluation and Architectural Extension of a Local SWE Agent

Ahmed Barakat, 202200168 - SW403, Fall 2026

## Abstract
(one paragraph, written after the runs)

## 1. Introduction
## 2. Related work
## 3. Method
### 3.1 Harness
### 3.2 Task selection
### 3.3 Model and hardware
## 4. Results
### Table 1 - Baseline per-instance results
| instance | repo | base commit | pre-test | post-test | resolved | steps | wall clock |
|---|---|---|---|---|---|---|---|
(filled from results/baseline/<run>/summary.json only)

### Table 2 - Failure taxonomy counts
(filled from analysis/failure_counts.json only)

### Table 3 - Intervention delta
| metric | baseline | intervention | delta |
|---|---|---|---|
(filled from the two summary.json files only)

## 5. Discussion and threats to validity
- No Docker sandbox on Kaggle; process sandbox used instead (see README).
- One model, one hardware configuration, four live-repo issues plus four SWE-bench Lite instances.
- AI tools used: disclose every one, per the brief.

## 6. Conclusion
## References
