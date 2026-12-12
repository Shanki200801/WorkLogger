"""Persist each day as <out>/YYYY/MM/YYYY-MM-DD.{json,md} and build the static site."""
import json
import shutil
from datetime import datetime
from pathlib import Path

import collectors
import summarizer
from config import ROOT


def day_paths(cfg, day: str):
    d = cfg["_output_dir"] / day[:4] / day[5:7]
    return d / f"{day}.json", d / f"{day}.md"


def has_day(cfg, day: str) -> bool:
    return day_paths(cfg, day)[0].exists()


def stats_of(day: dict) -> dict:
    c = day["commits"]
    return {
        "commits": len(c), "insertions": sum(x["insertions"] for x in c), "deletions": sum(x["deletions"] for x in c),
        "prs": len(day["prs"]), "reviews": len(day["reviews"]), "sessions": len(day["sessions"]),
        "meetings": len(day["meetings"]),
        "repos": sorted({x["repo"] for x in c} | {x["repo"] for x in day["prs"]} | {x["repo"] for x in day["reviews"]}
                        | {s["project"] for s in day["sessions"] if s["project"]}),
    }


def collect_day(cfg, day: str, ai: bool = True) -> dict:
    gh = collectors.collect_github(cfg, day)
    commits = (collectors.collect_git(cfg, day) + collectors.collect_github_commits(cfg, day)
               + collectors.collect_pr_commits(cfg, day, gh["prs"]))
    seen, uniq = set(), []
    for cm in commits:  # same commit can come from local git and a push event
        if cm["sha"] not in seen:
            seen.add(cm["sha"])
            uniq.append(cm)
    collectors.add_commit_stats(cfg, uniq)
    rec = {"date": day, "commits": sorted(uniq, key=lambda x: x["time"]), "prs": gh["prs"], "reviews": gh["reviews"],
           "sessions": collectors.collect_claude_sessions(cfg, day), "meetings": collectors.collect_meetings(cfg, day)}
    rec["stats"] = stats_of(rec)
    rec["empty"] = not any(rec[k] for k in ("commits", "prs", "reviews", "sessions", "meetings"))
    if not rec["empty"]:
        rec.update(summarizer.summarize(rec, cfg) if ai else summarizer.basic(rec))
    rec["generated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    jp, mp = day_paths(cfg, day)
    jp.parent.mkdir(parents=True, exist_ok=True)
    jp.write_text(json.dumps(rec, indent=1, ensure_ascii=False))
    if not rec["empty"]:
        mp.write_text(render_md(rec))
    elif mp.exists():
        mp.unlink()
    return rec


def render_md(d: dict) -> str:
    s = d["stats"]
    L = [f"# Work Log — {d['date']}", "", f"> {d.get('headline','')}", "",
         f"`{s['commits']} commits · +{s['insertions']}/-{s['deletions']} · {s['prs']} PRs · {s['reviews']} reviews · "
         f"{s['sessions']} Claude sessions · {s['meetings']} meetings`", "", "## Summary", d.get("summary", ""), "", "## Tasks"]
    for t in d.get("tasks", []):
        L.append(f"- **{t.get('title')}** ({t.get('repo') or '—'}, {t.get('type','other')}): {t.get('description','')}")
    if d["prs"]:
        L += ["", "## Pull requests"] + [f"- [{p['repo']}#{p['number']}]({p['url']}) {p['title']} _{p['state']}_" for p in d["prs"]]
    if d["reviews"]:
        L += ["", "## Reviews"] + [f"- [{p['repo']}#{p['number']}]({p['url']}) {p['title']} (by {p['author']})" for p in d["reviews"]]
    if d["commits"]:
        L += ["", "## Commits"] + [f"- `{c['sha']}` **{c['repo']}** {c['message']} (+{c['insertions']}/-{c['deletions']})" for c in d["commits"]]
    if d["meetings"]:
        L += ["", "## Meetings"] + [f"- {m['start']}–{m['end']} {m['title']}" for m in d["meetings"]]
    if d["sessions"]:
        L += ["", "## Claude Code sessions"] + [f"- **{x['project']}** — {x['n_prompts']} prompts, {x['tool_calls']} tool calls" for x in d["sessions"]]
    return "\n".join(L) + "\n"


def load_days(cfg) -> list[dict]:
    days = []
    for jp in sorted(cfg["_output_dir"].glob("[0-9][0-9][0-9][0-9]/[0-9][0-9]/*.json")):
        try:
            rec = json.loads(jp.read_text())
        except ValueError:
            continue
        if not rec.get("empty"):
            days.append(rec)
    return days


def build_site(cfg) -> Path:
    site = cfg["_output_dir"] / "site"
    site.mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "src" / "web" / "index.html", site / "index.html")
    (site / "data.js").write_text(data_js(cfg))
    return site


def data_js(cfg) -> str:
    payload = {"generated": datetime.now().astimezone().isoformat(timespec="seconds"), "days": load_days(cfg)}
    return "window.WORKLOG_DATA = " + json.dumps(payload, ensure_ascii=False) + ";\n"
