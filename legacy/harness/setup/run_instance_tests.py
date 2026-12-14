#!/usr/bin/env python3
"""Run one instance's FAIL_TO_PASS and PASS_TO_PASS sets against a rebuilt repo.

Two runners, because the two frameworks take different test ids:

  pytest style   lib/matplotlib/tests/test_pickle.py::test_complete[png]
  django style   test_serialize_type_model (migrations.test_writer.WriterTests)
                 -> converted to migrations.test_writer.WriterTests.test_serialize_type_model

Both sets are run as one batch per set, and the script prints the counts it
parsed plus the raw tail of the run. Nothing is inferred: if the counts cannot
be parsed the raw output is printed and the exit code is 3.

Usage:
    python3 run_instance_tests.py --instance pytest-dev__pytest-6116 \
        --repo-dir work/pytest-dev__pytest-6116 \
        --python work/pytest-dev__pytest-6116/.venv/bin/python \
        --meta manifests/instance_tests/pytest-dev__pytest-6116.json
"""

import argparse
import json
import os
import re
import subprocess
import sys

PYTEST_SUMMARY = re.compile(r"(\d+) (passed|failed|error)")
DJANGO_SUMMARY = re.compile(r"^(OK|FAILED)\b", re.MULTILINE)


def django_label(test_id):
    """'name (module.Class)' -> 'module.Class.name'; leave plain ids alone."""
    match = re.match(r"^(\S+) \((.+)\)$", test_id.strip())
    if match:
        return "%s.%s" % (match.group(2), match.group(1))
    return test_id.strip()


def well_formed_django_ids(ids):
    """Drop dataset entries that are not test ids at all.

    SWE-bench's PASS_TO_PASS extraction picks up docstring lines for some
    django instances; those arrive as plain sentences with spaces and no
    parentheses. They are reported, not silently dropped.
    """
    good, junk = [], []
    for test_id in ids:
        if re.match(r"^(\S+) \((.+)\)$", test_id.strip()):
            good.append(django_label(test_id))
        else:
            junk.append(test_id)
    return good, junk


def run_pytest(python, repo_dir, ids, extra_env):
    cmd = [python, "-m", "pytest", "-q", "-p", "no:cacheprovider"] + ids
    env = dict(os.environ, **extra_env)
    return subprocess.run(cmd, cwd=repo_dir, capture_output=True, text=True, env=env)


def run_django(python, repo_dir, ids, extra_env):
    cmd = [python, "tests/runtests.py", "--settings=test_sqlite", "-v", "1"] + ids
    env = dict(os.environ, **extra_env)
    return subprocess.run(cmd, cwd=repo_dir, capture_output=True, text=True, env=env)


def counts(text):
    """Return (passed, failed) parsed from a pytest or django run, or None."""
    passed = failed = 0
    seen = False
    for number, word in PYTEST_SUMMARY.findall(text):
        seen = True
        if word == "passed":
            passed += int(number)
        else:
            failed += int(number)
    if seen:
        return passed, failed
    if "OK" in DJANGO_SUMMARY.findall(text):
        match = re.search(r"^Ran (\d+) tests?", text, re.MULTILINE)
        if match:
            return int(match.group(1)), 0
    if "FAILED" in DJANGO_SUMMARY.findall(text):
        match = re.search(r"^Ran (\d+) tests?", text, re.MULTILINE)
        bad = re.search(r"failures=(\d+)", text) or re.search(r"errors=(\d+)", text)
        if match:
            return 0, int(bad.group(1)) if bad else int(match.group(1))
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--instance", required=True)
    parser.add_argument("--repo-dir", required=True)
    parser.add_argument("--python", required=True)
    parser.add_argument("--meta", required=True)
    parser.add_argument("--json-out", default=None)
    args = parser.parse_args()

    meta = json.load(open(args.meta))
    f2p = meta["FAIL_TO_PASS"]
    p2p = meta["PASS_TO_PASS"]
    extra_env = {"MPLBACKEND": "Agg", "SETUPTOOLS_SCM_PRETEND_VERSION": "3.7.0.dev0"}

    django = meta["repo"].startswith("django/")
    junk = []
    if django:
        f2p, junk_f2p = well_formed_django_ids(f2p)
        p2p, junk = well_formed_django_ids(p2p)
        junk = junk_f2p + junk
        if junk:
            print("NOTE: %d dataset entries were not test ids: %r" % (len(junk), junk))
        runner = run_django
    else:
        runner = run_pytest

    report = {
        "instance_id": args.instance,
        "base_commit": meta["base_commit"],
        "python": subprocess.run(
            [args.python, "-c", "import sys;print(sys.version.split()[0])"],
            capture_output=True,
            text=True,
        ).stdout.strip(),
        "non_test_id_entries": junk,
    }

    for name, ids in (("FAIL_TO_PASS", f2p), ("PASS_TO_PASS", p2p)):
        if not ids:
            continue
        result = runner(args.python, args.repo_dir, ids, extra_env)
        text = (result.stdout or "") + (result.stderr or "")
        parsed = counts(text)
        print("=" * 70)
        print("%s: %d ids, returncode %d" % (name, len(ids), result.returncode))
        print("\n".join(text.strip().splitlines()[-12:]))
        if parsed is None:
            print("could not parse counts from this run (exit 3)")
            report[name] = {"ids": len(ids), "returncode": result.returncode, "parsed": None}
            with open(args.json_out or "/dev/stdout", "w") as handle:
                json.dump(report, handle, indent=1)
            return 3
        passed, failed = parsed
        report[name] = {
            "ids": len(ids),
            "returncode": result.returncode,
            "passed": passed,
            "failed": failed,
        }
        print("%s: %d passed, %d failed" % (name, passed, failed))

    if args.json_out:
        with open(args.json_out, "w") as handle:
            json.dump(report, handle, indent=1)
            handle.write("\n")
    print("=" * 70)
    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
