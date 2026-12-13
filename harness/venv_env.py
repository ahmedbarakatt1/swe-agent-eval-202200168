"""Rebuild a SWE-bench Lite instance's test environment without Docker.

The brief asks for an isolated Docker sandbox. Kaggle cannot run a Docker daemon, so this is the
no-Docker alternative: a per-instance, era-pinned virtual environment built with uv, at the
instance's base commit, with only the test patch applied. The question it answers is narrow and
checkable: does FAIL_TO_PASS actually fail in this environment before any fix?

It writes one record per instance: whether the environment installed, whether the test patch
applied, the exit code of each FAIL_TO_PASS test, and the tail of the output. Nothing is inferred.

Usage:
  python harness/venv_env.py --instance django__django-14580 --python 3.9
  python harness/venv_env.py --all --out /kaggle/working/envs
"""

import argparse
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPEC = os.path.join(ROOT, "manifests", "assigned_instance_tests.json")

# The Python each repository used when the instance was filed. uv fetches these on demand.
ERA_PYTHON = {
    "pytest-dev__pytest-6116": "3.8",
    "django__django-14580": "3.9",
    "matplotlib__matplotlib-25332": "3.10",
    "scikit-learn__scikit-learn-13496": "3.7",
}

# Extra packages an editable install of the repo does not pull in by itself.
EXTRA = {
    "django__django-14580": [],
    "pytest-dev__pytest-6116": ["setuptools", "wheel"],
    "matplotlib__matplotlib-25332": ["setuptools", "wheel", "numpy<2", "pillow"],
    "scikit-learn__scikit-learn-13496": ["setuptools", "wheel", "numpy<1.20", "scipy<1.4", "cython<3"],
}


def sh(cmd, cwd=None, timeout=3600):
    p = subprocess.run(cmd, shell=True, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def run_one(task, out_root, py_override):
    iid = task["instance_id"]
    py = py_override or ERA_PYTHON.get(iid, "3.11")
    base = os.path.join(out_root, iid)
    repo = os.path.join(base, "repo")
    venv = os.path.join(base, "venv")
    rec = {"instance_id": iid, "repo": task["repo"], "base_commit": task["base_commit"],
           "python": py, "version": task.get("version")}

    if os.path.isdir(base):
        shutil.rmtree(base)
    os.makedirs(base, exist_ok=True)

    rc, out = sh("git clone -q https://github.com/%s %s && git -C %s checkout -q %s"
                 % (task["repo"], repo, repo, task["base_commit"]))
    rec["clone_ok"] = rc == 0
    if rc != 0:
        rec["clone_tail"] = out[-600:]
        return rec

    rc, out = sh("uv venv --python %s %s" % (py, venv))
    rec["venv_ok"] = rc == 0
    rec["venv_tail"] = out[-400:]
    if rc != 0:
        return rec

    pybin = os.path.join(venv, "bin", "python")
    extras = " ".join(EXTRA.get(iid, []))
    rc, out = sh("%s -m pip -q install -e . %s 2>&1 | tail -5" % (pybin, extras), cwd=repo, timeout=3600)
    rec["install_exit"] = rc
    rec["install_tail"] = out[-800:]

    patch_path = os.path.join(base, "test_patch.diff")
    with open(patch_path, "w") as fh:
        fh.write(task["test_patch"])
    rc, out = sh("git apply --whitespace=nowarn %s" % patch_path, cwd=repo)
    rec["test_patch_applied"] = rc == 0
    rec["test_patch_tail"] = out[-400:]

    results = []
    for node in task["FAIL_TO_PASS"]:
        if "::" in node:
            cmd = "%s -m pytest %s -q 2>&1 | tail -12" % (pybin, node)
        elif iid.startswith("django"):
            # Django's own runner takes dotted unittest ids, not pytest node ids.
            parts = node.split(" ")
            dotted = parts[0]
            cls = ""
            if len(parts) > 1:
                cls = parts[1].strip("()")
            cmd = "%s tests/runtests.py %s%s -v 1 2>&1 | tail -12" % (
                pybin, dotted.rsplit(".", 1)[0] if "." in dotted else dotted,
                "." + cls if cls else "")
        else:
            cmd = "%s -m pytest -q -k '%s' 2>&1 | tail -12" % (pybin, node.split(" ")[0])
        rc, out = sh(cmd, cwd=repo, timeout=1800)
        results.append({"node": node, "exit": rc, "tail": out[-700:],
                        "fails_at_base": rc != 0})
    rec["fail_to_pass"] = results
    rec["fails_at_base_count"] = sum(1 for r in results if r["fails_at_base"])
    rec["fails_at_base_all"] = all(r["fails_at_base"] for r in results)
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--instance", default="")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--python", default="")
    ap.add_argument("--out", default="/kaggle/working/envs")
    args = ap.parse_args()

    spec = json.load(open(SPEC))
    tasks = spec["tasks"]
    if args.instance:
        tasks = [t for t in tasks if t["instance_id"] == args.instance]
    os.makedirs(args.out, exist_ok=True)

    records = []
    for task in tasks:
        print("=== %s" % task["instance_id"], flush=True)
        rec = run_one(task, args.out, args.python)
        records.append(rec)
        print(json.dumps({k: rec.get(k) for k in
                          ("instance_id", "python", "venv_ok", "install_exit",
                           "test_patch_applied", "fails_at_base_count", "fails_at_base_all")}),
              flush=True)
        with open(os.path.join(args.out, "env_report.json"), "w") as fh:
            json.dump(records, fh, indent=1)
    print("DONE", len(records))


if __name__ == "__main__":
    main()
