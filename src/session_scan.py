"""Standalone (stdlib only) Claude Code session scanner.
Imported locally, and piped to `python3 -` over ssh for remote hosts:  python3 - <projects_dir> <start_epoch> <end_epoch>
"""
import glob
import json
import os
import sys
from datetime import datetime
from pathlib import Path

_SKIP = ("<", "[Request interrupted", "Caveat:", "[Image")


def _prompt_text(msg):
    c = msg.get("message", {}).get("content")
    if isinstance(c, list):
        c = "\n".join(b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text")
    if not isinstance(c, str):
        return None
    c = c.strip()
    return None if not c or c.startswith(_SKIP) else c


def scan(base, start, end):
    base = os.path.expanduser(base)
    sessions = []
    for f in glob.glob(os.path.join(base, "*", "*.jsonl")):
        try:
            if os.path.getmtime(f) < start:
                continue
        except OSError:
            continue
        s = {"id": Path(f).stem, "project": None, "cwd": None, "prompts": [], "tool_calls": 0, "first": None, "last": None}
        for line in open(f, errors="ignore"):
            try:
                m = json.loads(line)
            except ValueError:
                continue
            ts = m.get("timestamp")
            if not ts or m.get("isSidechain"):
                continue
            t = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            if not (start <= t.timestamp() < end):
                continue
            t = t.astimezone()
            s["first"] = s["first"] or t.isoformat()
            s["last"] = t.isoformat()
            if m.get("cwd") and not s["cwd"]:
                s["cwd"] = m["cwd"]
            if m.get("type") == "user" and not m.get("isMeta"):
                text = _prompt_text(m)
                if text:
                    s["prompts"].append({"time": t.isoformat(), "text": text[:400]})
            elif m.get("type") == "assistant":
                content = m.get("message", {}).get("content")
                if isinstance(content, list):
                    s["tool_calls"] += sum(1 for b in content if isinstance(b, dict) and b.get("type") == "tool_use")
        if s["prompts"]:
            s["project"] = Path(s["cwd"]).name if s["cwd"] else Path(f).parent.name
            s["n_prompts"] = len(s["prompts"])
            s["prompts"] = s["prompts"][:12]
            sessions.append(s)
    return sorted(sessions, key=lambda s: s["first"])


if __name__ == "__main__":
    print(json.dumps(scan(sys.argv[1], float(sys.argv[2]), float(sys.argv[3]))))
