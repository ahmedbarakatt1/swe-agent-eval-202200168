#!/usr/bin/env python3
"""Fetch test metadata for the four assigned SWE-bench Lite instances.

Reads the public SWE-bench Lite dataset (princeton-nlp/SWE-bench_Lite, test
split) through the HuggingFace datasets-server rows API, which needs no
pyarrow/datasets install.

Stored per instance, and nothing else:
    instance_id, repo, base_commit, environment_setup_commit, version,
    FAIL_TO_PASS, PASS_TO_PASS, test_patch, problem_statement

The gold patch (the `patch` field) and any hint text are deliberately NOT
written to disk, so no solution material can leak into the harness or into an
agent prompt. Do not add it.

Output, under --out-dir:
    <instance_id>.json    metadata, test_patch included as a string
    <instance_id>.patch   test_patch only, ready for `git apply`
    index.json            the four instance ids and their base commits

Usage:
    python3 fetch_instance_fields.py --out-dir manifests/instance_tests
"""

import argparse
import json
import os
import urllib.request

ROWS_URL = (
    "https://datasets-server.huggingface.co/rows"
    "?dataset=princeton-nlp%2FSWE-bench_Lite&config=default&split=test"
    "&offset={offset}&length={length}"
)

INSTANCES = [
    "pytest-dev__pytest-6116",
    "django__django-14580",
    "matplotlib__matplotlib-25332",
    "scikit-learn__scikit-learn-13496",
]

KEEP = [
    "instance_id",
    "repo",
    "base_commit",
    "environment_setup_commit",
    "version",
    "FAIL_TO_PASS",
    "PASS_TO_PASS",
    "test_patch",
    "problem_statement",
]


def fetch_rows(page=100):
    offset = 0
    while True:
        url = ROWS_URL.format(offset=offset, length=page)
        with urllib.request.urlopen(url, timeout=60) as response:
            payload = json.load(response)
        rows = payload.get("rows", [])
        if not rows:
            return
        for item in rows:
            yield item["row"]
        offset += page


def as_list(value):
    if isinstance(value, str):
        return json.loads(value)
    return list(value)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default="manifests/instance_tests")
    args = parser.parse_args()
    os.makedirs(args.out_dir, exist_ok=True)

    wanted = set(INSTANCES)
    found = {}
    for row in fetch_rows():
        if row["instance_id"] in wanted:
            record = {key: row[key] for key in KEEP}
            record["FAIL_TO_PASS"] = as_list(record["FAIL_TO_PASS"])
            record["PASS_TO_PASS"] = as_list(record["PASS_TO_PASS"])
            found[row["instance_id"]] = record

    missing = wanted - set(found)
    if missing:
        raise SystemExit("instances missing from the dataset: %s" % sorted(missing))

    index = []
    for instance_id in INSTANCES:
        record = found[instance_id]
        with open(os.path.join(args.out_dir, instance_id + ".json"), "w") as handle:
            json.dump(record, handle, indent=1, sort_keys=True)
            handle.write("\n")
        with open(os.path.join(args.out_dir, instance_id + ".patch"), "w") as handle:
            handle.write(record["test_patch"])
        index.append(
            {
                "instance_id": instance_id,
                "repo": record["repo"],
                "base_commit": record["base_commit"],
                "version": record["version"],
                "fail_to_pass": len(record["FAIL_TO_PASS"]),
                "pass_to_pass": len(record["PASS_TO_PASS"]),
            }
        )
        print(
            "%-38s %s  F2P=%d P2P=%d"
            % (
                instance_id,
                record["base_commit"][:12],
                len(record["FAIL_TO_PASS"]),
                len(record["PASS_TO_PASS"]),
            )
        )

    with open(os.path.join(args.out_dir, "index.json"), "w") as handle:
        json.dump({"seed": 202200168, "instances": index}, handle, indent=1)
        handle.write("\n")
    print("wrote %d instances to %s" % (len(index), args.out_dir))


if __name__ == "__main__":
    main()
