# SW403 - One-page summary of the evaluation harness

Student: Ahmed Barakat (202200168)
Assignment: Empirical Evaluation & Architectural Extension of Local SWE Agents
Harness repository: https://github.com/ahmedbarakatt1/swe-agent-eval-202200168
Execution environment: Kaggle notebook, NVIDIA T4 x2, no Docker available (process runtime only)

## What the harness does

It turns a merged pull request into a reproducible software-engineering task and measures an
agent against it, without relying on Docker or on any hosted model.

For each task the harness:

1. Clones the repository at the pull request's base commit.
2. Applies the regression test file from the pull request, so the new tests exist before the
   agent runs. Without this step the "fail to pass" condition cannot be observed, because the
   fix PR adds its own tests.
3. Runs the test command and records `pre_test_exit`. A task is only valid if this is non-zero.
4. Runs the agent in process mode against the local model through an OpenAI-compatible endpoint,
   saving the full trajectory and the wall-clock seconds.
5. Extracts the diff the agent left in the working tree, records `patch_bytes` and
   `files_changed`, then runs the same test command again and records `post_test_exit`.
6. Marks the task `resolved` only when the post-test passes.

Every row in the results table comes from a command the harness actually ran. Raw artifacts are
kept per task: `trajectory.jsonl`, `candidate.patch`, `pre_test.log`, `post_test.log`,
`prompt.txt`, `summary.json`.

## Two agent scaffolds

**Tool-calling scaffold.** OpenHands CLI driving the local model. Because the model is served by
Ollama, the harness runs a small adapter between them: Ollama returns no native tool calls for
OpenHands' request shape, so the adapter parses a JSON tool call out of the model's text and
re-emits it as a proper `tool_calls` entry. The adapter logs every request and response
(`shim_log.jsonl`) with the tool count, whether a conversion fired, the finish reason and the
head of the model's reply. Two SDK-level fixes are applied by the bootstrap: a patch that stops
the SDK sending reasoning parameters Ollama rejects, and the process runtime that replaces Docker.

**Single-shot scaffold.** A second path that does not use OpenHands at all: the issue text, the
tail of the failing test output and the candidate source files are sent in one prompt, the model
returns a unified diff, and the harness applies it and runs the same post-test. This exists
because the tool-calling loop stops at the first prose turn, and a comparison between a
tool-calling loop and a one-shot patch is a more useful result than a single broken setup.

## What is measured

Per task: pre-test exit code, agent wall-clock seconds, trajectory size, patch bytes, files
changed, post-test exit code, resolved flag, and (tool-calling scaffold) the tool-call conversion
rate and the tool the model chose. Across tasks: resolved rate, and counts of each failure mode
in the taxonomy (prose turn ends the episode, wrong tool selected, patch did not apply, patch
applied but tests still fail).

## Known limitations (threats to validity)

- No Docker on Kaggle, so the agent runs in process mode; this differs from the containerised
  setup SWE-bench assumes and is recorded as a threat to validity rather than hidden.
- A single quantised local model per run, so results say more about the scaffold-model pair than
  about either alone.
- Interactive GPU sessions on Kaggle are capped at one per account and 30 GPU-hours per week,
  which bounds the number of episodes per session.
