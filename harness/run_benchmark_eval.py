"""Run the coding agent on the four assigned SWE-bench Lite instances, without Docker.

`run_eval.py` clones the repository itself, which is right for the real-world track but wrong here.
These instances need the era-pinned environment built by `harness/setup/setup_*.sh`, and that
environment's editable install points at the checkout the setup script created. Running the agent in
a fresh clone would test its edits against a different interpreter.

So this runner works inside each prepared instance directory, which the setup scripts lay out as:

  work/<instance>/              git checkout at the base commit, test patch applied
  work/<instance>/.venv         era-pinned uv interpreter (3.8 / 3.10), where the script made one
  work/mamba/<env>/bin/python   era-pinned micromamba interpreter (sklearn: Python 3.7)
  work/<instance>.result.json   what the setup script measured at the base commit

The interpreter is never assumed. Each setup script records the Python it used in
`work/<instance>.result.json`, and the runner resolves the interpreter from that record: the uv
`.venv` when there is one, otherwise the micromamba environment the script built. A missing or
mismatched interpreter is reported as a harness failure (`interpreter_not_found`), and a pre-test
run whose counts cannot be parsed is reported as `pre_test_not_run`. Neither is ever recorded as a
measured zero, and the agent is not started until the fail-to-pass gate has genuinely run.

Per instance: reset the checkout, run FAIL_TO_PASS through the kit's run_instance_tests.py (it must
fail), run OpenHands headless with the issue text in that directory, take `git diff` as the
candidate patch, run the tests again, and record both exits plus the trajectory.

Usage:
  python3 harness/run_benchmark_eval.py --envs work --run-id bench_arm \
      --model openai/qwen2.5-coder:14b --base-url http://127.0.0.1:11434/v1 --agent-timeout 420
"""

import argparse
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def run(cmd, cwd=None, env=None, timeout=None):
    started = time.time()
    try:
        proc = subprocess.run(cmd, shell=isinstance(cmd, str), cwd=cwd, env=env, timeout=timeout,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        out, code = proc.stdout, proc.returncode
    except subprocess.TimeoutExpired as exc:
        partial = exc.stdout or ""
        if isinstance(partial, bytes):
            partial = partial.decode("utf-8", "replace")
        out, code = partial + "\n[runner] timed out after %ss\n" % timeout, 124
    except FileNotFoundError as exc:
        out, code = "[runner] cannot execute %r: %s\n" % (cmd, exc), 127
    return code, out, round(time.time() - started, 1)


def recorded_setup(envs, instance):
    """What the instance's setup script measured at the base commit, or None."""
    path = os.path.join(envs, instance + ".result.json")
    if not os.path.isfile(path):
        return None
    try:
        with open(path) as handle:
            return json.load(handle)
    except ValueError:
        return None


def interpreter_candidates(envs, repo):
    """Every interpreter a setup script may have built for this instance, most likely first."""
    found = []
    uv_python = os.path.join(repo, ".venv", "bin", "python")
    if os.path.isfile(uv_python):
        found.append(uv_python)
    mamba_root = os.path.join(envs, "mamba")
    if os.path.isdir(mamba_root):
        for name in sorted(os.listdir(mamba_root)):
            candidate = os.path.join(mamba_root, name, "bin", "python")
            if os.path.isfile(candidate):
                found.append(candidate)
    return found


def python_version(path):
    code, out, _ = run([path, "-c", "import sys; print('%d.%d.%d' % sys.version_info[:3])"],
                       timeout=180)
    text = (out or "").strip().splitlines()
    return text[-1].strip() if code == 0 and text else None


def resolve_interpreter(envs, repo, setup):
    """Pick the interpreter whose major.minor matches the one the setup script recorded."""
    want = (setup or {}).get("python") or ""
    want_short = ".".join(want.split(".")[:2])
    checked = []
    for candidate in interpreter_candidates(envs, repo):
        version = python_version(candidate)
        checked.append({"path": candidate, "version": version})
        if not want_short or (version or "").startswith(want_short + "."):
            return candidate, version, checked
    return None, None, checked


def instance_tests(instance, repo, python, meta, json_out):
    """Run this instance's FAIL_TO_PASS/PASS_TO_PASS and return the parsed report."""
    code, out, secs = run([sys.executable,
                           os.path.join(HERE, "setup", "run_instance_tests.py"),
                           "--instance", instance, "--repo-dir", repo, "--python", python,
                           "--meta", meta, "--json-out", json_out], timeout=1800)
    report = None
    if os.path.isfile(json_out):
        try:
            report = json.load(open(json_out))
        except ValueError:
            report = None
    return code, out, secs, report


def run_instance(instance, envs, args):
    # Absolute paths throughout: run_instance_tests.py changes directory before it
    # launches the interpreter, so a relative interpreter path would not resolve.
    repo = os.path.abspath(os.path.join(envs, instance))
    envs = os.path.abspath(envs)
    meta = os.path.join(ROOT, "manifests", "instance_tests", instance + ".json")
    setup = recorded_setup(envs, instance)
    rec = {"instance_id": instance}
    missing = {"repo": not os.path.isdir(os.path.join(repo, ".git")),
               "result_json": setup is None, "meta": not os.path.isfile(meta)}
    if any(missing.values()):
        rec["status"] = "environment_missing"
        rec["missing"] = missing
        return rec

    python, used_version, checked = resolve_interpreter(envs, repo, setup)
    rec["setup_python"] = setup.get("python")
    rec["interpreter_candidates"] = checked
    if python is None:
        rec["status"] = "interpreter_not_found"
        return rec
    rec["python"] = python
    rec["python_version"] = used_version

    meta_data = json.load(open(meta))
    rec.update({"repo": meta_data["repo"], "base_commit": meta_data["base_commit"],
                "version": meta_data.get("version")})
    out_dir = os.path.abspath(os.path.join(args.out, args.run_id, instance))
    os.makedirs(out_dir, exist_ok=True)

    # Back to the base commit, then put the instance's test patch back: the setup script
    # applied it, and a bare `git checkout -- .` would take the FAIL_TO_PASS tests away
    # again. `git clean` is deliberately not used, because the era-pinned editable install
    # leaves compiled extension modules untracked in the source tree.
    run("git checkout -- .", cwd=repo)
    test_patch = os.path.join(ROOT, "manifests", "instance_tests", instance + ".patch")
    if os.path.isfile(test_patch):
        code, out, _ = run(["git", "apply", test_patch], cwd=repo)
        if code != 0:
            already, _, _ = run(["git", "apply", "--reverse", "--check", test_patch], cwd=repo)
            if already != 0:
                rec["status"] = "test_patch_failed"
                rec["test_patch_output"] = out[-2000:]
                return rec
    # Commit the test patch before the agent runs, so `git diff` afterwards is the agent's
    # own work and not the harness's test patch. Without this the candidate patch silently
    # contains the FAIL_TO_PASS tests themselves.
    code, out, _ = run(["git", "-c", "user.email=harness@localhost", "-c", "user.name=harness",
                        "commit", "-aqm", "harness: instance test patch"], cwd=repo)
    rec["test_patch_committed"] = code == 0

    code, out, secs, report = instance_tests(instance, repo, python, meta,
                                             os.path.join(out_dir, "pre_tests.json"))
    with open(os.path.join(out_dir, "pre_tests.log"), "w") as handle:
        handle.write(out)
    if report is None:
        # The gate never produced counts. That is a harness failure, not a measurement.
        rec.update({"pre_exit": code, "pre_seconds": secs,
                    "pre_f2p_passed": None, "pre_f2p_failed": None,
                    "status": "pre_test_not_run"})
        return rec
    f2p = report.get("FAIL_TO_PASS") or {}
    rec.update({"pre_exit": code, "pre_seconds": secs,
                "pre_f2p_passed": f2p.get("passed"), "pre_f2p_failed": f2p.get("failed")})
    if not (f2p.get("passed") or 0) and not (f2p.get("failed") or 0):
        rec["status"] = "pre_test_no_tests_ran"
        return rec
    if (f2p.get("failed") or 0) == 0:
        rec["status"] = "no_failure_to_fix"
        return rec

    env = dict(os.environ)
    env.update({"LLM_MODEL": args.model, "LLM_BASE_URL": args.base_url, "LLM_API_KEY": "ollama",
                "RUNTIME": "process", "OPENHANDS_SUPPRESS_BANNER": "1",
                "MPLBACKEND": "Agg", "SETUPTOOLS_SCM_PRETEND_VERSION": meta_data.get("version", "")})
    prompt = (meta_data.get("problem_statement") or meta_data.get("issue") or "")[:12000]
    code, out, secs = run(["openhands", "--headless", "--json", "--override-with-envs",
                           "-t", prompt], cwd=repo, env=env, timeout=args.agent_timeout)
    rec.update({"agent_exit": code, "agent_seconds": secs, "trajectory_bytes": len(out)})
    with open(os.path.join(out_dir, "trajectory.jsonl"), "w") as handle:
        handle.write(out)

    code, diff, _ = run("git diff", cwd=repo)
    patch_path = os.path.join(out_dir, "candidate.patch")
    with open(patch_path, "w") as handle:
        handle.write(diff)
    rec["patch_bytes"] = os.path.getsize(patch_path)
    # An empty patch is still re-tested, so every row carries a post-test log that shows the
    # instance stayed unresolved. It is reported as no_patch_produced, never as a zero-byte
    # patch that was somehow evaluated, and `resolved` stays false for it.
    empty_patch = rec["patch_bytes"] == 0

    code, out, secs, report = instance_tests(instance, repo, python, meta,
                                             os.path.join(out_dir, "post_tests.json"))
    with open(os.path.join(out_dir, "post_tests.log"), "w") as handle:
        handle.write(out)
    if report is None:
        rec.update({"post_exit": code, "post_seconds": secs,
                    "post_f2p_passed": None, "post_f2p_failed": None,
                    "resolved": None, "status": "post_test_not_run"})
        return rec
    f2p = report.get("FAIL_TO_PASS") or {}
    rec.update({"post_exit": code, "post_seconds": secs,
                "post_f2p_passed": f2p.get("passed"), "post_f2p_failed": f2p.get("failed")})
    rec["resolved"] = bool(not empty_patch and code == 0 and (f2p.get("failed") or 0) == 0
                           and (f2p.get("passed") or 0) > 0)
    rec["status"] = "no_patch_produced" if empty_patch else "ok"
    return rec


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--envs", default=os.path.join(ROOT, "work"))
    parser.add_argument("--out", default=os.path.join(ROOT, "runs"))
    parser.add_argument("--run-id", default="bench_arm")
    parser.add_argument("--model", default="openai/qwen2.5-coder:14b")
    parser.add_argument("--base-url", default="http://127.0.0.1:11434/v1")
    parser.add_argument("--agent-timeout", type=int, default=420)
    parser.add_argument("--instances", nargs="*", default=None)
    args = parser.parse_args()

    if args.instances:
        ids = args.instances
    else:
        ids = sorted(d for d in os.listdir(args.envs)
                     if os.path.isdir(os.path.join(args.envs, d, ".git")))
    os.makedirs(os.path.join(args.out, args.run_id), exist_ok=True)
    summary_path = os.path.join(args.out, args.run_id, "summary.json")
    results = []
    for instance in ids:
        print("[bench] %s" % instance, flush=True)
        rec = run_instance(instance, args.envs, args)
        results.append(rec)
        print(json.dumps({k: rec.get(k) for k in ("instance_id", "status", "python_version",
                                                  "pre_f2p_passed", "pre_f2p_failed",
                                                  "patch_bytes", "post_f2p_passed",
                                                  "post_f2p_failed", "resolved",
                                                  "agent_seconds")}), flush=True)
        with open(summary_path, "w") as handle:
            json.dump({"run_id": args.run_id, "model": args.model,
                       "agent_timeout_seconds": args.agent_timeout, "results": results},
                      handle, indent=1)

    resolved = sum(1 for r in results if r.get("resolved"))
    applied = sum(1 for r in results if r.get("patch_bytes"))
    gated = sum(1 for r in results if isinstance(r.get("pre_f2p_failed"), int))
    print("TOTALS episodes=%d gated=%d applied=%d resolved=%d" % (len(results), gated, applied, resolved))
    return 0


if __name__ == "__main__":
    sys.exit(main())
