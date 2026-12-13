# Intervention (one architectural change)

Placeholder until the baseline is complete. Rules for what goes here:
- exactly one change, implemented as a patch against the baseline harness;
- motivated by a failure mode that actually appears in the baseline trajectories, with the count that
  justifies it;
- measured by re-running the same manifest with the same model, seed and hardware, and reporting the
  delta in resolved instances, steps and wall-clock time.

Candidates, to be chosen after the baseline counts exist (not before):
1. A pre-edit reproduction gate: the agent must run the failing test and quote the traceback before
   any file write. Targets `reproduction_failure` and `localisation_error`.
2. A diff-scope guard: reject a patch that touches test files or more than N files, and feed the
   rejection back as an observation. Targets `over_broad_edit` and `regression`.
