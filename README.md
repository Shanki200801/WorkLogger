# WorkLogger

Daily work log from **local git**, **GitHub** (via `gh`), **Claude Code sessions** and optionally **Google Calendar**
(`gcalcli`). Each day is summarised by your local Claude Code CLI (Sonnet) and browsable in a filterable web page.
Python stdlib only — no `pip install` (`publish` also needs `cryptography`).

**Dev-server workflow:** local git scanning is off (`local_git: false`). Commits come from GitHub — push events plus the
commits of your PRs (covers private org repos) — and Claude Code sessions are also read from `remote_hosts` (the dev
server, set in gitignored `config/config.local.json`) over ssh. Unpushed work on the server isn't seen until it's pushed.

## Use

```bash
python3 src/main.py run                 # today + any missing day in the last 7
python3 src/main.py run --since 30      # backfill a month
python3 src/main.py run --date 2026-12-11 --force
python3 src/main.py run --no-ai         # skip Claude, plain summaries
python3 src/main.py serve               # http://127.0.0.1:8765  (↻ button re-collects today)
python3 src/main.py install-schedule    # weekdays 17:30 via launchd (uninstall-schedule to remove)
```

Output goes to `output_dir` (default `~/Workspace/worklogs`): `YYYY/MM/YYYY-MM-DD.{md,json}` plus `site/`
(`index.html` + `data.js`, also openable straight from disk).

## Web page filters
Date range + presets, free-text search, sources (commits / PRs / reviews / Claude / meetings), task type, repos.
Filters live in the URL hash, so views are bookmarkable.

## Config (`config/config.json`)
`repo_roots` are scanned one level deep for git repos; commits are matched by each repo's `user.email` plus
`author_emails`. `github_usernames` feed `gh search prs` (needs `gh auth login`). The summariser runs
`claude -p --model sonnet` in a temp dir with no tools, hooks or settings, and falls back to a plain summary on failure.
Everything stays local; nothing is pushed anywhere.

## Publishing (GitHub Pages, password-gated)
`python3 src/main.py publish` (or `run --publish`) pushes an AES-256-GCM-encrypted copy to `pages_repo`; the page asks
for the password and decrypts in the browser. Change it any time with `python3 src/main.py set-password` (prompts twice,
writes `~/.config/worklogger/env` as `WORKLOGGER_PASSWORD`, sets the repo secret, re-encrypts and pushes).
Both need the personal gh login (`git-personal` first).
