"""Summarise a day with the local Claude Code CLI (Sonnet). Falls back to a plain summary."""
import json
import re
import shutil
import subprocess
import tempfile

PROMPT = """You write a developer's daily work log from raw activity data.
Return ONLY a JSON object (no prose, no code fences) with this shape:
{{"headline": "<=90 chars, what the day was about",
 "summary": "2-4 sentences, first person, plain language, past tense",
 "tasks": [{{"title": "short task name", "repo": "repo name or null",
            "type": "feature|fix|review|research|ops|meeting|docs|other",
            "description": "1-2 sentences: what was done and the outcome"}}]}}
Rules: group related commits/PRs/Claude sessions into one task; 2-8 tasks; only state what the data shows;
do not invent ticket numbers; Claude session prompts show intent, commits and PRs show outcomes.

DATE: {date}
DATA:
{data}
"""


def _compact(day: dict, limit: int = 24000) -> str:
    data = {
        "commits": [{"repo": c["repo"], "msg": c["message"], "+": c["insertions"], "-": c["deletions"]} for c in day["commits"]],
        "prs": [{"repo": p["repo"], "title": p["title"], "state": p["state"]} for p in day["prs"]],
        "reviews": [{"repo": p["repo"], "title": p["title"], "author": p["author"]} for p in day["reviews"]],
        "meetings": day["meetings"],
        "claude_sessions": [{"project": s["project"], "prompts": [p["text"][:250] for p in s["prompts"]]} for s in day["sessions"]],
    }
    text = json.dumps(data, ensure_ascii=False)
    return text[:limit]


def _extract_json(text: str):
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    start, end = text.find("{"), text.rfind("}")
    return json.loads(text[start:end + 1])


def basic(day: dict) -> dict:
    repos = sorted({c["repo"] for c in day["commits"]})
    bits = []
    if day["commits"]:
        bits.append(f"{len(day['commits'])} commits across {len(repos)} repos")
    if day["prs"]:
        bits.append(f"{len(day['prs'])} PRs")
    if day["reviews"]:
        bits.append(f"{len(day['reviews'])} reviews")
    if day["sessions"]:
        bits.append(f"{len(day['sessions'])} Claude sessions")
    tasks = [{"title": r, "repo": r, "type": "other",
              "description": "; ".join(c["message"] for c in day["commits"] if c["repo"] == r)[:200]} for r in repos]
    return {"headline": ", ".join(bits).capitalize() or "No activity", "summary": "Worked on " + ", ".join(bits) + ".", "tasks": tasks, "ai": False}


def summarize(day: dict, cfg: dict) -> dict:
    if not shutil.which("claude"):
        return basic(day)
    model = cfg["summarizer"]["model"]
    cmd = ["claude", "-p", "--model", model, "--no-session-persistence", "--tools", "",
           "--disable-slash-commands", "--setting-sources", ""]
    try:
        # neutral cwd: no project CLAUDE.md / hooks leak into the output
        with tempfile.TemporaryDirectory() as tmp:
            r = subprocess.run(cmd, input=PROMPT.format(date=day["date"], data=_compact(day)), cwd=tmp,
                               capture_output=True, text=True, timeout=cfg["summarizer"]["timeout_seconds"])
        if r.returncode != 0:
            raise RuntimeError(r.stderr.strip()[:200])
        out = _extract_json(r.stdout)
        out["ai"] = True
        out.setdefault("tasks", [])
        return out
    except Exception as e:  # noqa: BLE001 - any failure -> fallback, never lose the day
        print(f"  summariser failed ({e}); using basic summary")
        return basic(day)
