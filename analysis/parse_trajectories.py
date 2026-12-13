"""Turn the recorded episodes into the Part 2 metrics table and the failure taxonomy.

Inputs (all inside this repository, nothing is fetched):

  results/episodes.json                       one record per episode, with where each number came from
  results/baseline/<run>/<inst>/              candidate.patch, pre_test.log, post_test.log
  results/intervention/<run>/<inst>/          same, for the single-shot runs
  results/trajectories/<run>/<inst>/          trajectory.jsonl (or trajectory.head_tail.txt)

Outputs:

  analysis/metrics.csv            one row per episode
  analysis/failure_taxonomy.csv   one row per failed episode, with the class and the evidence

Every column is read from a file or parsed out of a log. A column that cannot be computed from
the artifacts is left empty rather than guessed, and the `source` column says where the record
itself came from.

Usage:
  python analysis/parse_trajectories.py
"""

import csv
import json
import os
import re
import statistics

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARTIFACT_ROOTS = [os.path.join(ROOT, "results", "baseline"), os.path.join(ROOT, "results", "intervention")]
TRAJ_ROOT = os.path.join(ROOT, "results", "trajectories")
OUT_DIR = os.path.join(ROOT, "analysis")


def read_text(path):
    try:
        with open(path, errors="replace") as fh:
            return fh.read()
    except Exception:
        return ""


def find_instance_dir(run_id, inst):
    for root in ARTIFACT_ROOTS:
        d = os.path.join(root, run_id, inst)
        if os.path.isdir(d):
            return d
    return None


def summary_tails(run_id):
    """post_test_tail text per instance from results/summaries/<run>.json, when present."""
    path = os.path.join(ROOT, "results", "summaries", "%s.json" % run_id)
    try:
        data = json.load(open(path))
    except Exception:
        return {}
    out = {}
    for rec in data.get("results") or []:
        key = rec.get("id") or rec.get("instance_id")
        if key:
            out[key] = rec.get("post_test_tail") or ""
    return out


def find_trajectory(run_id, inst):
    for name in ("trajectory.jsonl", "trajectory.head_tail.txt"):
        p = os.path.join(TRAJ_ROOT, run_id, inst, name)
        if os.path.isfile(p):
            return p, name
    return None, None


def parse_trajectory(path):
    """(steps, prompt_tokens, completion_tokens) from an OpenHands event log.

    Only the JSON event lines are counted; the CLI's plain-text preamble and its rendered
    conversation summary are skipped. Token counts are None when the log carries no usage block.
    """
    steps = 0
    tok_in = tok_out = None
    if not path or not os.path.isfile(path):
        return None, None, None
    for line in read_text(path).split("\n"):
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except Exception:
            continue
        blob = json.dumps(ev)
        if re.search(r'"(action|tool_calls|tool_name)"', blob):
            steps += 1
        for key, is_in in (("prompt_tokens", True), ("completion_tokens", False)):
            m = re.search(r'"%s"\s*:\s*(\d+)' % key, blob)
            if m:
                if is_in:
                    tok_in = (tok_in or 0) + int(m.group(1))
                else:
                    tok_out = (tok_out or 0) + int(m.group(1))
    return steps, tok_in, tok_out


def classify(ep, post_log, steps):
    """One root-cause class per failed episode, plus the evidence that decided it."""
    if ep.get("resolved"):
        return "", ""
    status = ep.get("status") or ""
    patch_bytes = ep.get("patch_bytes")
    if status == "patch_apply_failed":
        return "malformed_diff", "status=patch_apply_failed; diff_bytes=%s; git apply and GNU patch both refused" % ep.get("diff_bytes")
    if patch_bytes in (0, None):
        if steps:
            return "no_patch_produced", "patch_bytes=%r; %d tool-call events in the trajectory and an empty working-tree diff" % (patch_bytes, steps)
        return "no_patch_produced", "patch_bytes=%r; no trajectory available" % patch_bytes
    tail = post_log[-3000:]
    if "SyntaxError" in tail:
        return "patch_breaks_module", "post_test.log contains SyntaxError"
    if re.search(r"error during collection|ImportError|ModuleNotFoundError", tail):
        return "patch_breaks_import", "post_test.log shows a collection/import error"
    if re.search(r"\d+ failed", tail):
        return "patch_applied_fix_wrong", "post_test.log reports failing tests after the patch"
    return "unclassified", "post_test_exit=%r with no matching pattern" % ep.get("post_test_exit")


def main():
    episodes = json.load(open(os.path.join(ROOT, "results", "episodes.json")))
    os.makedirs(OUT_DIR, exist_ok=True)
    metrics, taxonomy = [], []

    for ep in episodes:
        run_id, inst = ep["run_id"], ep["instance_id"]
        idir = find_instance_dir(run_id, inst)
        patch_text = read_text(os.path.join(idir, "candidate.patch")) if idir else ""
        post_log = read_text(os.path.join(idir, "post_test.log")) if idir else ""
        if not post_log:
            post_log = summary_tails(run_id).get(inst, "")
        traj_path, traj_name = find_trajectory(run_id, inst)
        steps, tok_in, tok_out = parse_trajectory(traj_path)

        metrics.append({
            "run_id": run_id,
            "scaffold": ep.get("scaffold"),
            "instance_id": inst,
            "resolved": bool(ep.get("resolved")),
            "status": ep.get("status"),
            "pre_test_exit": ep.get("pre_test_exit"),
            "post_test_exit": ep.get("post_test_exit"),
            "diff_bytes": ep.get("diff_bytes"),
            "patch_bytes": ep.get("patch_bytes"),
            "candidate_patch_file_bytes": len(patch_text) if patch_text else 0,
            "apply_method": ep.get("apply_method"),
            "llm_seconds": ep.get("llm_seconds"),
            "agent_seconds": ep.get("agent_seconds"),
            "trajectory_bytes": ep.get("trajectory_bytes"),
            "trajectory_file": traj_name or "",
            "steps": steps,
            "prompt_tokens": tok_in,
            "completion_tokens": tok_out,
            "source": ep.get("source"),
        })

        cause, evidence = classify(ep, post_log, steps)
        if cause:
            taxonomy.append({
                "run_id": run_id,
                "instance_id": inst,
                "failure_class": cause,
                "evidence": evidence,
                "artifact": (os.path.relpath(os.path.join(idir, "post_test.log"), ROOT)
                             if idir and os.path.isfile(os.path.join(idir, "post_test.log"))
                             else ep.get("source", "")),
                "patch_bytes": ep.get("patch_bytes"),
                "post_test_exit": ep.get("post_test_exit"),
            })

    with open(os.path.join(OUT_DIR, "metrics.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(metrics[0].keys()))
        w.writeheader()
        w.writerows(metrics)

    cols = ["run_id", "instance_id", "failure_class", "evidence", "artifact", "patch_bytes", "post_test_exit"]
    with open(os.path.join(OUT_DIR, "failure_taxonomy.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(taxonomy)

    for run_id in sorted({m["run_id"] for m in metrics}):
        rows = [m for m in metrics if m["run_id"] == run_id]
        resolved = sum(1 for r in rows if r["resolved"])
        print("%-8s episodes=%d resolved=%d pass@1=%.3f" % (run_id, len(rows), resolved, resolved / len(rows)))
    secs = [r["llm_seconds"] for r in metrics if isinstance(r.get("llm_seconds"), (int, float))]
    if secs:
        print("llm seconds: mean %.1f over %d episodes" % (statistics.mean(secs), len(secs)))
    ag = [r["agent_seconds"] for r in metrics if isinstance(r.get("agent_seconds"), (int, float))]
    if ag:
        print("agent seconds (recorded): %s" % ", ".join("%.1f" % a for a in ag))
    st = [r["steps"] for r in metrics if isinstance(r.get("steps"), int)]
    print("episodes with a parsed trajectory: %d, tool-call events: %s" % (
        len(st), ", ".join("%s/%s=%d" % (m["run_id"], m["instance_id"], m["steps"])
                           for m in metrics if isinstance(m.get("steps"), int))))
    classes = sorted({t["failure_class"] for t in taxonomy})
    print("failure classes: %s" % (", ".join(
        "%s=%d" % (c, sum(1 for t in taxonomy if t["failure_class"] == c)) for c in classes) or "none"))


if __name__ == "__main__":
    main()
