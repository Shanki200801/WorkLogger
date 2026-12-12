import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULTS = {
    "github_usernames": [],
    "author_emails": [],
    "repo_roots": [],
    "repos": [],
    "exclude_repos": [],
    "output_dir": "~/Workspace/worklogs",
    "claude_projects_dir": "~/.claude/projects",
    "summarizer": {"model": "sonnet", "timeout_seconds": 240},
    "days_to_check_back": 7,
    "schedule": {"hour": 17, "minute": 30},
    "serve_port": 8765,
    "password_env": "WORKLOGGER_PASSWORD",
    "local_git": False,
    "remote_hosts": [],
}


def expand(p: str) -> Path:
    return Path(os.path.expanduser(p)).resolve()


def load(path: str | None = None) -> dict:
    cfg_path = Path(path) if path else ROOT / "config" / "config.json"
    cfg = json.loads(json.dumps(DEFAULTS))
    if cfg_path.exists():
        user = json.loads(cfg_path.read_text())
        for k, v in user.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
    local = cfg_path.with_name("config.local.json")  # gitignored: private hosts etc.
    if local.exists():
        cfg.update(json.loads(local.read_text()))
    cfg["_output_dir"] = expand(cfg["output_dir"])
    return cfg
