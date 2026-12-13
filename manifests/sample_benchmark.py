"""Deterministic ID-seeded sampling of the benchmark track (Part 1).

Rule: take the SWE-bench Lite test split, sort the instances by instance_id, and draw 4 of them
with random.Random(<UniversityID>).sample(). The seed is the student ID, so the same four
instances come out on any machine.

The instance list is read from a cached copy (manifests/swebench_lite_instances.json) so the
sample is reproducible offline. Refresh the cache with --refresh, which reads the public
HuggingFace datasets-server API for princeton-nlp/SWE-bench_Lite.

Usage:
  python manifests/sample_benchmark.py                 # sample from the cache
  python manifests/sample_benchmark.py --refresh       # re-download the instance list first
"""

import argparse
import json
import os
import random
import urllib.request

SEED = 202200168
SAMPLE_SIZE = 4
HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "swebench_lite_instances.json")
OUT = os.path.join(HERE, "assigned_instances.json")
API = ("https://datasets-server.huggingface.co/rows?dataset=princeton-nlp%2FSWE-bench_Lite"
       "&config=default&split=test&offset=%d&length=100")


def refresh_cache():
    rows = []
    for offset in (0, 100, 200):
        with urllib.request.urlopen(API % offset, timeout=120) as fh:
            payload = json.loads(fh.read())
        for item in payload.get("rows", []):
            row = item.get("row") or {}
            rows.append({
                "instance_id": row.get("instance_id"),
                "repo": row.get("repo"),
                "base_commit": row.get("base_commit"),
            })
    with open(CACHE, "w") as fh:
        json.dump(rows, fh, indent=1)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    args = ap.parse_args()

    if args.refresh or not os.path.isfile(CACHE):
        rows = refresh_cache()
    else:
        with open(CACHE) as fh:
            rows = json.load(fh)

    rows = [r for r in rows if r.get("instance_id")]
    rows.sort(key=lambda r: r["instance_id"])
    picked = random.Random(SEED).sample(rows, SAMPLE_SIZE)

    out = {
        "track": "swebench_lite",
        "dataset": "princeton-nlp/SWE-bench_Lite",
        "split": "test",
        "seed": SEED,
        "sample_size": SAMPLE_SIZE,
        "sample_rule": "instances sorted by instance_id, then random.Random(%d).sample(rows, %d)"
                       % (SEED, SAMPLE_SIZE),
        "pool_size": len(rows),
        "status": "assigned only - not executed",
        "note": "These four instances are the deterministic assignment for the benchmark track. "
                "They were sampled and recorded, but no episode was run on them: the episodes in "
                "results/ are all on the real-world track (sqlglot). The report says so.",
        "tasks": picked,
    }
    with open(OUT, "w") as fh:
        json.dump(out, fh, indent=1)
    print("wrote %s with %d instances from a pool of %d" % (OUT, len(picked), len(rows)))
    for p in picked:
        print("  ", p["instance_id"], p["repo"], p["base_commit"][:12])


if __name__ == "__main__":
    main()
