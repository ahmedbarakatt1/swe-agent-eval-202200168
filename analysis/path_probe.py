"""Offline, unscored path diagnostic. Never runs recorded commands."""
from itertools import islice
import json
import os
from pathlib import Path
import re
import subprocess
import sys


MAX_BYTES = 120
PAIRED = Path(__file__).resolve().parents[1] / "paired"
INSTANCE = "sqlglot-9591"
BASE = "e56e68afc9ea2277a43e6a00f3810be4d70183eb"


def package_tree():
    manifest = json.loads((PAIRED / "live_repo_manifest.json").read_text(encoding="utf-8"))
    item, = (i for i in manifest["instances"] if i["instance_id"] == INSTANCE)
    if item["repo"] != "tobymao/sqlglot" or item["base_commit"] != BASE:
        raise ValueError("Unexpected SQLGlot base; refusing to probe a different tree")
    names = subprocess.check_output([
        "git", "--no-replace-objects", "--no-lazy-fetch",
        "--git-dir=" + str(Path(os.getenv('SW403_CACHE','D:/SW403-lab/inputs')) / 'sqlglot.git'),
        "ls-tree", "-r", "--name-only", "-z", BASE, "--", "sqlglot/",
    ])
    paths = {p for p in names.decode("utf-8").split("\0") if package_path(p)}
    if not paths:
        raise ValueError("Empty SQLGlot package tree")
    return paths


def package_path(path):
    return bool(re.fullmatch(r"sqlglot/(?:[a-zA-Z0-9_]+/)*[a-zA-Z0-9_]+\.py", path)) and not any(
        p in ("test", "tests") or p.startswith("test_") for p in path.split("/")
    )


def suggest(request, tracked):
    """Select the longest common suffix of complete path components."""
    if not package_path(request):
        return None
    paths = {p for p in tracked if package_path(p)}
    if request in paths:
        return None
    parts = request.split("/")
    for start in range(len(parts) - 1):
        suffix = "/" + "/".join(parts[start:])
        matches = [path for path in paths if ("/" + path).endswith(suffix)]
        if matches:
            if len(matches) != 1 or len(matches[0].encode("utf-8")) > MAX_BYTES:
                return None
            return matches[0]
    return None


def lookup(context, line, paths):
    events = PAIRED / "results" / "baseline" / str(context) / INSTANCE / "events.jsonl"
    with events.open(encoding="utf-8") as stream:
        action, result = map(json.loads, islice(stream, line - 1, line + 1))
    if (action["kind"] != "ActionEvent" or action["action"]["kind"] != "ShellAction"
            or result["kind"] != "ObservationEvent" or result["action_id"] != action["id"]
            or not action.get('tool_call_id') or result.get('tool_call_id') != action['tool_call_id']
            or result["observation"]["kind"] != "ShellOutput"):
        raise ValueError("Expected a paired shell action and observation")
    match = re.fullmatch(r'git grep -[ln] "([A-Za-z_ ]+)" (\S+)', action["action"]["command"])
    if not match or not package_path(match[2]):
        raise ValueError("Unexpected search syntax")
    query, path = match.groups()
    content, = result["observation"]["content"]
    status, _, output = content["text"].partition("\n")
    missing = f"fatal: ambiguous argument '{path}': unknown revision or path not in the working tree."
    if status == "exit=128" and output.startswith(missing) and path not in paths:
        diagnosis = "missing_path"
    elif status == "exit=1" and not output.strip() and path in paths:
        diagnosis = "tracked_no_text_match"
    else:
        raise ValueError("Unexpected grep evidence for the pinned tree")
    return {
        "context": context, "action_line": line, "query": query, "path": path,
        "exit": int(status.removeprefix("exit=")), "diagnosis": diagnosis,
        "suggestion": suggest(path, paths) if diagnosis == "missing_path" else None,
    }


def report():
    paths = package_tree()
    return {
        "mode": "offline_unscored", "instance": INSTANCE, "base_commit": BASE,
        "eligible_paths": len(paths), "max_suggestion_bytes": MAX_BYTES,
        "lookups": [lookup(24576, 3, paths), lookup(32768, 3, paths), lookup(32768, 11, paths)],
        "synthetic_suggestions": {
            # This miniature tie fixture never enters the real lookup candidate set.
            "ambiguous": suggest("sqlglot/typo/parsers/example.py", [
                "sqlglot/a/parsers/example.py", "sqlglot/b/parsers/example.py",
            ]),
            "unknown_basename": suggest("sqlglot/sql/parsers/no_such_dialect.py", paths),
            "basename_only": suggest("sqlglot/not_parsers/snowflake.py", paths),
        },
    }


def render():
    return (json.dumps(report(), indent=2) + "\n").encode("utf-8")


if __name__ == "__main__":
    artifact = Path(__file__).with_suffix(".json")
    if sys.argv[1:] == ["--write"]:
        artifact.write_bytes(render())
        print("Wrote", artifact)
    elif sys.argv[1:] == ["--check"]:
        if artifact.read_bytes() != render():
            raise SystemExit("Diagnostic differs from path_probe.json")
        print("Byte-identical offline diagnostic:", artifact)
    else:
        raise SystemExit("Usage: path_probe.py --write | --check")
