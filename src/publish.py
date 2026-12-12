"""Publish an AES-GCM-encrypted copy of the site to GitHub Pages.

Only ciphertext is ever committed. The password comes from $WORKLOGGER_PASSWORD (legacy: WORKLOGGER_PASSCODE)
(or ~/.config/worklogger/env, created 0600 on first publish) and from the repo's
WORKLOGGER_PASSWORD Actions secret; change it with `main.py set-password`.
Needs the `cryptography` package and a gh/git login that can push to `pages_repo`.
"""
import base64
import getpass
import json
import os
import re
import secrets
import shlex
import subprocess
import sys
from pathlib import Path

import store
from config import ROOT

ENV_FILE = Path.home() / ".config" / "worklogger" / "env"
ITER = 600_000
VAR = "WORKLOGGER_PASSWORD"


def get_passcode(var_name: str = VAR) -> str:
    for var in (var_name, "WORKLOGGER_PASSCODE"):
        if os.environ.get(var):
            return os.environ[var]
    if ENV_FILE.exists():
        m = re.search(r"WORKLOGGER_(?:PASSWORD|PASSCODE)=['\"]?([^'\"\n]+)", ENV_FILE.read_text())
        if m:
            return m.group(1)
    write_env(secrets.token_urlsafe(24))
    print(f"generated a password → {ENV_FILE} (0600). `source` it or export it in your shell profile.")
    return get_passcode()


def write_env(pw: str):
    ENV_FILE.parent.mkdir(parents=True, exist_ok=True)
    ENV_FILE.write_text(f"export {VAR}={shlex.quote(pw)}\n")
    ENV_FILE.chmod(0o600)


def encrypt(plaintext: str, passcode: str) -> dict:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    salt, iv = os.urandom(16), os.urandom(12)
    key = PBKDF2HMAC(hashes.SHA256(), 32, salt, ITER).derive(passcode.encode())
    ct = AESGCM(key).encrypt(iv, plaintext.encode(), None)
    b = lambda x: base64.b64encode(x).decode()  # noqa: E731
    return {"salt": b(salt), "iv": b(iv), "ct": b(ct), "iter": ITER}


def sh(cmd, cwd, check=True, **kw):
    return subprocess.run(cmd, cwd=cwd, check=check, text=True, capture_output=True, **kw)


def publish(cfg, set_secret=False):
    repo = cfg.get("pages_repo")
    if not repo:
        sys.exit("config: set pages_repo, e.g. \"Shanki200801/worklogger-site\"")
    pw = get_passcode(cfg.get("password_env", VAR))
    pages = cfg["_output_dir"] / "pages"
    pages.mkdir(parents=True, exist_ok=True)
    payload = {"generated": json.loads(store.data_js(cfg)[len("window.WORKLOG_DATA = "):-2])["generated"],
               "days": store.load_days(cfg)}
    enc = encrypt(json.dumps(payload, ensure_ascii=False), pw)
    (pages / "data.enc.js").write_text("window.WORKLOG_ENC = " + json.dumps(enc) + ";\n")
    html = (ROOT / "src" / "web" / "index.html").read_text().replace('src="data.js"', 'src="data.enc.js"')
    (pages / "index.html").write_text(html)
    (pages / ".nojekyll").write_text("")
    (pages / "README.md").write_text("Encrypted WorkLogger site (AES-256-GCM, PBKDF2). Needs a passcode.\n")

    if not (pages / ".git").exists():
        sh(["git", "init", "-q", "-b", "main"], pages)
    if sh(["gh", "repo", "view", repo], pages, check=False).returncode != 0:
        sh(["gh", "repo", "create", repo, "--public", "--description", "Encrypted WorkLogger site"], pages)
    url = f"https://github.com/{repo}.git"
    if sh(["git", "remote"], pages).stdout.split() == []:
        sh(["git", "remote", "add", "origin", url], pages)
    sh(["git", "add", "-A"], pages)
    if sh(["git", "diff", "--cached", "--quiet"], pages, check=False).returncode != 0:
        sh(["git", "commit", "-q", "-m", "update encrypted worklog"], pages)
    r = sh(["git", "push", "-u", "origin", "main"], pages, check=False)
    if r.returncode != 0:
        sys.exit("push failed (is the personal gh/git login active?):\n" + r.stderr.strip())
    sh(["gh", "api", "-X", "POST", f"repos/{repo}/pages", "-f", "source[branch]=main", "-f", "source[path]=/"], pages, check=False)
    if set_secret:
        sh(["gh", "secret", "set", VAR, "--repo", repo], pages, input=pw)
        print(f"set Actions secret {VAR}")
    owner, name = repo.split("/")
    print(f"published → https://{owner.lower()}.github.io/{name}/")


def set_password(cfg, republish=True):
    """Prompt for a new password; save to the env file and the repo secret; re-encrypt + push."""
    repo = cfg.get("pages_repo")
    if not repo:
        sys.exit("config: set pages_repo")
    pw = getpass.getpass("New password: ")
    if len(pw) < 12:
        sys.exit("too short: use 12+ chars (the ciphertext is public, so guesses can be tried offline)")
    if getpass.getpass("Repeat: ") != pw:
        sys.exit("passwords differ")
    r = sh(["gh", "secret", "set", VAR, "--repo", repo], ROOT, check=False, input=pw)
    if r.returncode != 0:
        sys.exit("gh secret failed (personal gh login active?), nothing changed:\n" + r.stderr.strip())
    write_env(pw)
    os.environ[VAR] = pw
    print(f"saved to {ENV_FILE} and repo secret {VAR}")
    if republish:
        publish(cfg)
    else:
        print("site still uses the OLD password until you run `publish`")
