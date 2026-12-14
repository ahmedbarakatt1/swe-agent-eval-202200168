#!/usr/bin/env python3
"""SW403 evaluation harness: one headless agent attempt per issue, artifacts kept.

Each task: clone at base commit -> run its tests (must fail) -> let OpenHands
attempt the fix headless against the local Ollama model -> capture the trajectory
and the git diff -> re-run the tests -> record the outcome.

Nothing here invents a result: every field in summary.json comes from a command
that actually ran in this process.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

DEFAULT_TEST_TIMEOUT = 900
DEFAULT_AGENT_TIMEOUT = 2400


def run(cmd, cwd=None, env=None, timeout=None, log_path=None):
    """Run a command, tee its output to log_path, return (exit_code, output)."""
    started = time.time()
    try:
        proc = subprocess.run(
            cmd, cwd=cwd, env=env, timeout=timeout,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        out, code = proc.stdout, proc.returncode
    except subprocess.TimeoutExpired as exc:
        # TimeoutExpired carries bytes even when text=True, so decode before concatenating.
        partial = exc.stdout or ""
        if isinstance(partial, bytes):
            partial = partial.decode("utf-8", "replace")
        out = partial + f"\n[harness] timed out after {timeout}s\n"
        code = 124
    if log_path:
        Path(log_path).write_text(out)
    return code, out, round(time.time() - started, 1)


def build_prompt(task):
    return (
        "You are fixing a bug in a Python repository checked out at {path}.\n"
        "Issue:\n{issue}\n\n"
        "Steps: explore the code, reproduce the failure, edit the source, and run the "
        "tests to confirm. Do not edit test files. Finish when the tests pass.\n"
        "The tests for this repository are run with: {test_command}\n"
    ).format(path=task["workdir"], issue=task["issue"].strip(),
             test_command=task["test_command"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", default="runs")
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--model", default=os.environ.get("OH_MODEL", "openai/qwen2.5-coder:1.5b"))
    ap.add_argument("--base-url", default=os.environ.get("OH_BASE_URL", "http://127.0.0.1:11434/v1"))
    ap.add_argument("--api-key", default=os.environ.get("OH_API_KEY", "ollama"))
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only", default="", help="comma separated task ids")
    ap.add_argument("--test-timeout", type=int, default=DEFAULT_TEST_TIMEOUT)
    ap.add_argument("--agent-timeout", type=int, default=DEFAULT_AGENT_TIMEOUT)
    ap.add_argument("--keep-repos", action="store_true")
    args = ap.parse_args()

    manifest = json.loads(Path(args.manifest).read_text())
    default_repo = manifest.get("repo")
    tasks = []
    for task in manifest["tasks"]:
        task.setdefault("repo", default_repo)
        missing = [k for k in ("id", "repo", "base_commit", "test_command", "issue") if not task.get(k)]
        if missing:
            raise SystemExit(f"manifest task {task.get('id')!r} is missing {missing}")
        tasks.append(task)
    if args.only:
        wanted = {t.strip() for t in args.only.split(",") if t.strip()}
        tasks = [t for t in tasks if t["id"] in wanted]
    if args.limit:
        tasks = tasks[: args.limit]

    run_id = args.run_id or time.strftime("%Y%m%d-%H%M%S")
    run_dir = Path(args.out) / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    agent_env = dict(os.environ)
    agent_env.update({
        "LLM_MODEL": args.model,
        "LLM_BASE_URL": args.base_url,
        "LLM_API_KEY": args.api_key,
        "RUNTIME": "process",           # no Docker daemon inside a Kaggle notebook
        "OPENHANDS_SUPPRESS_BANNER": "1",
    })

    results = []
    for task in tasks:
        task_dir = run_dir / task["id"]
        task_dir.mkdir(parents=True, exist_ok=True)
        repo_dir = task_dir / "repo"
        record = {"id": task["id"], "repo": task["repo"], "base_commit": task["base_commit"],
                  "test_command": task["test_command"], "model": args.model}
        print(f"[harness] {task['id']} -> {repo_dir}", flush=True)

        if repo_dir.exists():
            shutil.rmtree(repo_dir)
        code, out, secs = run(["git", "clone", "--quiet", task["repo"], str(repo_dir)],
                              log_path=task_dir / "clone.log", timeout=600)
        if code != 0:
            record.update({"status": "clone_failed", "exit_code": code, "seconds": secs})
            results.append(record)
            continue
        code, out, secs = run(["git", "-C", str(repo_dir), "checkout", "--quiet", task["base_commit"]],
                              log_path=task_dir / "checkout.log", timeout=300)
        if code != 0:
            record.update({"status": "checkout_failed", "exit_code": code, "seconds": secs})
            results.append(record)
            continue

        # A live-repo fix usually ADDS its regression test, so at the base commit the
        # suite passes. Apply only the test-file hunks of the fix commit to create a
        # genuine fail-to-pass instance; the agent still has to fix the source.
        test_patch = Path(__file__).resolve().parents[1] / "tasks" / task["id"] / "test_patch.diff"
        if test_patch.exists():
            tp_code, _, _ = run(["git", "-C", str(repo_dir), "apply", "-v", str(test_patch)],
                                log_path=task_dir / "test_patch.log", timeout=180)
            record["test_patch_applied"] = tp_code == 0
            record["test_patch"] = str(test_patch.relative_to(Path(__file__).resolve().parents[1]))
            if tp_code != 0:
                record["status"] = "test_patch_failed"
                results.append(record)
                continue
        else:
            record["test_patch_applied"] = False

        test_cmd = ["bash", "-lc", task["test_command"]]
        pre_code, _, pre_secs = run(test_cmd, cwd=repo_dir, timeout=args.test_timeout,
                                    log_path=task_dir / "pre_test.log")
        record["pre_test_exit"] = pre_code
        record["pre_test_seconds"] = pre_secs

        t = dict(task)
        t["workdir"] = str(repo_dir)
        prompt = build_prompt(t)
        (task_dir / "prompt.txt").write_text(prompt)

        agent_cmd = ["openhands", "--headless", "--json", "--override-with-envs", "-t", prompt]
        agent_code, agent_out, agent_secs = run(
            agent_cmd, cwd=repo_dir, env=agent_env, timeout=args.agent_timeout,
            log_path=task_dir / "trajectory.jsonl")
        record["agent_exit"] = agent_code
        record["agent_seconds"] = agent_secs
        record["trajectory_bytes"] = (task_dir / "trajectory.jsonl").stat().st_size

        diff_code, diff, _ = run(["git", "-C", str(repo_dir), "diff", "--", ".",
                                  ":(exclude)tests/"], timeout=120)
        (task_dir / "candidate.patch").write_text(diff)
        record["patch_bytes"] = len(diff)
        record["files_changed"] = sorted({
            line.split(" b/")[-1][2:] for line in diff.splitlines() if line.startswith("diff --git ")
        })

        post_code, _, post_secs = run(test_cmd, cwd=repo_dir, timeout=args.test_timeout,
                                      log_path=task_dir / "post_test.log")
        record["post_test_exit"] = post_code
        record["post_test_seconds"] = post_secs
        record["resolved"] = bool(post_code == 0 and record["patch_bytes"] > 0)
        record["status"] = "ok"
        results.append(record)

        if not args.keep_repos:
            shutil.rmtree(repo_dir, ignore_errors=True)
        (run_dir / "summary.json").write_text(json.dumps(
            {"run_id": run_id, "manifest": args.manifest, "model": args.model,
             "results": results}, indent=2))

    (run_dir / "summary.json").write_text(json.dumps(
        {"run_id": run_id, "manifest": args.manifest, "model": args.model,
         "results": results}, indent=2))
    resolved = sum(1 for r in results if r.get("resolved"))
    print(f"[harness] {resolved}/{len(results)} resolved -> {run_dir/'summary.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
