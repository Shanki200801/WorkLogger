"""Collectors: each returns plain dicts for one local calendar day."""
import json
import re
import shutil
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

import session_scan
from config import expand


def _run(cmd, cwd=None, timeout=60, stdin=None):
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, input=stdin)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 else None


def _day_bounds(day: str):
    start = datetime.strptime(day, "%Y-%m-%d").astimezone()  # local tz
    return start, start + timedelta(days=1)


# ---------------------------------------------------------------- local git
def discover_repos(cfg) -> list[Path]:
    repos = {expand(p) for p in cfg["repos"]}
    for root in cfg["repo_roots"]:
        r = expand(root)
        if not r.is_dir():
            continue
        if (r / ".git").exists():
            repos.add(r)
        for child in sorted(r.iterdir()):
            if child.is_dir() and (child / ".git").exists():
                repos.add(child)
    excluded = {expand(p) for p in cfg["exclude_repos"]} | {Path(p).name for p in cfg["exclude_repos"]}
    return sorted(p for p in repos if p not in excluded and p.name not in excluded)


def _web_url(remote: str | None):
    if not remote:
        return None
    remote = remote.strip()
    m = re.match(r"git@([^:]+):(.+?)(?:\.git)?$", remote) or re.match(r"https?://(?:[^@/]+@)?([^/]+)/(.+?)(?:\.git)?$", remote)
    return f"https://{m.group(1)}/{m.group(2)}" if m else None


def collect_git(cfg, day: str) -> list[dict]:
    if not cfg.get("local_git", False):
        return []
    start, end = _day_bounds(day)
    extra = list(cfg["author_emails"])
    commits, seen = [], set()
    for repo in discover_repos(cfg):
        emails = set(extra)
        for scope in ([], ["--global"]):
            e = _run(["git", "config", *scope, "user.email"], cwd=repo)
            if e and e.strip():
                emails.add(e.strip())
        if not emails:
            continue
        pattern = "|".join(re.escape(e) for e in emails)
        out = _run(
            ["git", "log", "--all", "--no-merges", "-E", f"--author={pattern}",
             f"--since={start.isoformat()}", f"--until={end.isoformat()}",
             "--numstat", "--pretty=format:%x1e%H%x1f%aI%x1f%s%x1f%D"],
            cwd=repo,
        )
        if not out:
            continue
        web = _web_url(_run(["git", "remote", "get-url", "origin"], cwd=repo))
        for block in out.split("\x1e"):
            if not block.strip():
                continue
            head, _, stats = block.partition("\n")
            sha, date, subject, refs = (head.split("\x1f") + ["", "", "", ""])[:4]
            if sha in seen:
                continue
            seen.add(sha)
            ins = dele = files = 0
            for line in stats.splitlines():
                parts = line.split("\t")
                if len(parts) == 3:
                    files += 1
                    ins += int(parts[0]) if parts[0].isdigit() else 0
                    dele += int(parts[1]) if parts[1].isdigit() else 0
            commits.append({
                "repo": repo.name, "sha": sha[:9], "time": date, "message": subject,
                "files": files, "insertions": ins, "deletions": dele,
                "url": f"{web}/commit/{sha}" if web else None,
            })
    return sorted(commits, key=lambda c: c["time"])


# ------------------------------------------------------------------- GitHub
def collect_github(cfg, day: str) -> dict:
    """PRs authored/updated and PRs reviewed that day, via the gh CLI."""
    out = {"prs": [], "reviews": []}
    if not shutil.which("gh"):
        return out
    fields = "repository,title,url,state,number,createdAt,updatedAt,closedAt,isDraft,author"
    seen = set()
    for user in cfg["github_usernames"]:
        for kind, flag in (("prs", "--author"), ("reviews", "--reviewed-by")):
            raw = _run(["gh", "search", "prs", flag, user, "--updated", day, "--json", fields, "--limit", "50"], timeout=60)
            if not raw:
                continue
            for pr in json.loads(raw):
                if kind == "reviews" and pr["author"]["login"].lower() == user.lower():
                    continue
                key = (kind, pr["url"])
                if key in seen:
                    continue
                seen.add(key)
                out[kind].append({
                    "repo": pr["repository"]["name"], "repo_full": pr["repository"]["nameWithOwner"],
                    "title": pr["title"], "url": pr["url"], "number": pr["number"],
                    "state": "draft" if pr["isDraft"] else pr["state"].lower(),
                    "created": pr["createdAt"], "updated": pr["updatedAt"], "closed": pr.get("closedAt"),
                    "author": pr["author"]["login"],
                })
    return out


# ------------------------------------------------------------ Claude Code
def collect_claude_sessions(cfg, day: str) -> list[dict]:
    """Local ~/.claude/projects plus any `remote_hosts` (e.g. the dev server) over ssh."""
    start, end = _day_bounds(day)
    sessions = session_scan.scan(str(expand(cfg["claude_projects_dir"])), start.timestamp(), end.timestamp())
    for h in cfg.get("remote_hosts", []):
        src = Path(session_scan.__file__).read_text()
        out = _run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", h["ssh"], "python3", "-",
                    h.get("projects_dir", "~/.claude/projects"), str(start.timestamp()), str(end.timestamp())] , timeout=120, stdin=src)
        if out is None:
            print(f"  remote {h.get('name', h['ssh'])}: unreachable, skipped")
            continue
        for s in json.loads(out):
            s["host"] = h.get("name", h["ssh"])
            sessions.append(s)
    return sorted(sessions, key=lambda s: s["first"])


# ----------------------------------------------------------------- calendar
def collect_meetings(cfg, day: str) -> list[dict]:
    """Optional: needs `gcalcli` (pip install gcalcli) already authorised."""
    if not shutil.which("gcalcli"):
        return []
    nxt = (datetime.strptime(day, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d")
    raw = _run(["gcalcli", "agenda", day, nxt, "--tsv", "--nocolor"], timeout=60)
    meetings = []
    for line in (raw or "").splitlines()[1:]:
        p = line.split("\t")
        if len(p) >= 5 and p[0] == day and p[1]:
            meetings.append({"start": p[1], "end": p[3], "title": p[4]})
    return meetings


# ------------------------------------------------- GitHub commits (push events)
def collect_github_commits(cfg, day: str) -> list[dict]:
    """Commits you pushed that day, from the GitHub events API (covers work done on the dev server)."""
    if not shutil.which("gh"):
        return []
    start, end = _day_bounds(day)
    commits, seen = [], set()
    for user in cfg["github_usernames"]:
        raw = _run(["gh", "api", f"users/{user}/events?per_page=100", "--paginate"], timeout=90)
        if not raw:
            continue
        for ev in _flatten(raw):
            if ev.get("type") != "PushEvent":
                continue
            t = datetime.fromisoformat(ev["created_at"].replace("Z", "+00:00")).astimezone()
            if not (start <= t < end):
                continue
            repo = ev["repo"]["name"]
            for cm in ev["payload"].get("commits", []):
                if cm["sha"] in seen or not cm.get("distinct", True):
                    continue
                seen.add(cm["sha"])
                commits.append({"repo": repo.split("/")[-1], "repo_full": repo, "sha": cm["sha"][:9], "time": t.isoformat(),
                                "message": cm["message"].splitlines()[0], "files": 0, "insertions": 0, "deletions": 0,
                                "url": f"https://github.com/{repo}/commit/{cm['sha']}", "_full": cm["sha"]})
    return commits


def collect_pr_commits(cfg, day: str, prs: list[dict]) -> list[dict]:
    """Private org repos don't show in the events API, so also read the commits of your PRs that day."""
    start, end = _day_bounds(day)
    users = {u.lower() for u in cfg["github_usernames"]}
    out = []
    for pr in prs:
        raw = _run(["gh", "api", f"repos/{pr['repo_full']}/pulls/{pr['number']}/commits?per_page=100", "--paginate"], timeout=60)
        if not raw:
            continue
        for cm in _flatten(raw):
            login = ((cm.get("author") or {}).get("login") or "").lower()
            when = cm["commit"]["author"]["date"]
            t = datetime.fromisoformat(when.replace("Z", "+00:00")).astimezone()
            if login in users and start <= t < end:
                out.append({"repo": pr["repo"], "repo_full": pr["repo_full"], "sha": cm["sha"][:9], "time": t.isoformat(),
                            "message": cm["commit"]["message"].splitlines()[0], "files": 0, "insertions": 0, "deletions": 0,
                            "url": cm["html_url"], "_full": cm["sha"]})
    return out


def _flatten(raw: str) -> list:
    dec, i, items = json.JSONDecoder(), 0, []
    raw = raw.strip()
    while i < len(raw):
        obj, j = dec.raw_decode(raw, i)
        items.extend(obj if isinstance(obj, list) else [obj])
        i = j
        while i < len(raw) and raw[i].isspace():
            i += 1
    return items


def add_commit_stats(cfg, commits: list[dict]):
    for cm in commits[: cfg.get("max_commit_stat_lookups", 60)]:
        if cm.get("_full") and not cm["insertions"]:
            raw = _run(["gh", "api", f"repos/{cm['repo_full']}/commits/{cm['_full']}", "--jq", "[.stats.additions,.stats.deletions,(.files|length)]"], timeout=30)
            if raw:
                cm["insertions"], cm["deletions"], cm["files"] = json.loads(raw)
    for cm in commits:
        cm.pop("_full", None)
        cm.pop("repo_full", None)
