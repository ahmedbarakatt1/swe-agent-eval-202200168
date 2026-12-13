#!/usr/bin/env python3
"""Deterministic SWE-bench Lite sample (4 instances, seed 202200168).

Requires the official dataset: pip install datasets
Writes manifests/swebench_lite_manifest.json in the same shape as the live-repo
manifest so run_eval.py can run either one.
"""
import json
import random
from pathlib import Path

SEED = 202200168
N = 4


def main():
    from datasets import load_dataset  # imported here so the file is readable without the dep

    ds = load_dataset("princeton-nlp/SWE-bench_Lite", split="test")
    rows = sorted(ds, key=lambda r: r["instance_id"])
    picked = random.Random(SEED).sample(rows, N)
    tasks = []
    for r in picked:
        tasks.append({
            "id": r["instance_id"],
            "repo": f"https://github.com/{r['repo']}",
            "base_commit": r["base_commit"],
            "issue": r["problem_statement"],
            "test_command": "python -m pytest -q " + " ".join(
                (r.get("FAIL_TO_PASS") or "").strip("[]").replace("'", "").split(", ")[:1]
            ) if r.get("FAIL_TO_PASS") else "python -m pytest -q",
            "fail_to_pass": r.get("FAIL_TO_PASS"),
            "pass_to_pass": r.get("PASS_TO_PASS"),
        })
    out = Path(__file__).resolve().parents[1] / "manifests" / "swebench_lite_manifest.json"
    out.write_text(json.dumps({
        "track": "swebench_lite",
        "dataset": "princeton-nlp/SWE-bench_Lite",
        "seed": SEED,
        "sample_size": N,
        "sample_rule": "instances sorted by instance_id, then random.Random(seed).sample",
        "tasks": tasks,
    }, indent=2))
    print(f"wrote {out} with {len(tasks)} tasks")


if __name__ == "__main__":
    main()
