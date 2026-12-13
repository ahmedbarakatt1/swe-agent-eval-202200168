#!/usr/bin/env python3
"""Turn an OpenHands --headless --json trajectory into normalised events.

Reads runs/<run>/<task>/trajectory.jsonl and writes events.jsonl plus a small
per-task profile (steps, tool mix, first failing command, whether the agent ever
ran the tests). The failure taxonomy in analysis/ is applied on top of this.
"""
import json
import sys
from collections import Counter
from pathlib import Path


def normalise(path):
    events = []
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            events.append({"type": "unparsed", "raw": line[:400]})
            continue
        kind = obj.get("type") or obj.get("event") or "unknown"
        action = obj.get("action") or obj.get("tool") or ""
        events.append({"type": kind, "action": action,
                       "text": json.dumps(obj)[:4000]})
    return events


def profile(events, test_command=""):
    actions = Counter(e["action"] for e in events if e["type"] == "action")
    ran_tests = any(test_command.split()[0] in e["text"] for e in events) if test_command else None
    return {"events": len(events), "actions": dict(actions), "ran_tests": ran_tests}


def main():
    if len(sys.argv) < 2:
        print("usage: trajectory.py <trajectory.jsonl> [test_command]", file=sys.stderr)
        return 2
    events = normalise(sys.argv[1])
    out = Path(sys.argv[1]).with_name("events.jsonl")
    out.write_text("\n".join(json.dumps(e) for e in events))
    print(json.dumps(profile(events, sys.argv[2] if len(sys.argv) > 2 else ""), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
