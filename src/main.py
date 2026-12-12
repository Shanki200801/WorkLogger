#!/usr/bin/env python3
"""WorkLogger: collect git/GitHub/Claude/calendar activity, summarise with local Claude (Sonnet), browse in a web page.

  main.py run [--date D] [--since N] [--force] [--no-ai]   collect + summarise
  main.py build                                             rebuild the static site
  main.py publish [--set-secret]                            encrypted site → GitHub Pages
  main.py set-password [--no-publish]                       new site password → env file + gh secret + re-encrypt
  main.py serve [--port P]                                  build + serve http://127.0.0.1:8765
  main.py install-schedule | uninstall-schedule             weekday launchd job
"""
import argparse
import http.server
import json
import os
import plistlib
import subprocess
import sys
import threading
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
import store  # noqa: E402
import publish  # noqa: E402

LABEL = "com.shashank.worklogger"
_lock = threading.Lock()


def today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def days_to_process(cfg, args) -> list[str]:
    if args.date:
        return [args.date]
    n = args.since if args.since is not None else cfg["days_to_check_back"]
    out = []
    for i in range(n, -1, -1):
        d = (datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d")
        if args.force or d == today() or not store.has_day(cfg, d):
            out.append(d)
    return out


def cmd_run(cfg, args):
    with _lock:
        for d in days_to_process(cfg, args):
            print(f"{d}: collecting...", flush=True)
            rec = store.collect_day(cfg, d, ai=not args.no_ai)
            s = rec["stats"]
            print(f"  {'empty' if rec['empty'] else rec.get('headline', '')}  "
                  f"[{s['commits']}c {s['prs']}pr {s['reviews']}rv {s['sessions']}cc {s['meetings']}mt]")
        site = store.build_site(cfg)
    print(f"site: {site / 'index.html'}")
    if getattr(args, "publish", False):
        publish.publish(cfg)


def cmd_serve(cfg, args):
    site = store.build_site(cfg)
    port = args.port or cfg["serve_port"]

    class H(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(site), **k)

        def do_GET(self):
            if self.path.split("?")[0] == "/data.js":
                body = store.data_js(cfg).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/javascript; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                super().do_GET()

        def do_POST(self):
            if self.path != "/api/refresh":
                return self.send_error(404)
            with _lock:
                store.collect_day(cfg, today(), ai=True)
            body = b'{"ok":true}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), H)
    print(f"WorkLogger → http://127.0.0.1:{port}  (Ctrl-C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


def plist_path() -> Path:
    return Path.home() / "Library/LaunchAgents" / f"{LABEL}.plist"


def cmd_install(cfg, args):
    hh, mm = cfg["schedule"]["hour"], cfg["schedule"]["minute"]
    logdir = cfg["_output_dir"]
    logdir.mkdir(parents=True, exist_ok=True)
    plist = {
        "Label": LABEL,
        "ProgramArguments": [sys.executable, str(Path(__file__).resolve()), "run"],
        "StartCalendarInterval": [{"Weekday": d, "Hour": hh, "Minute": mm} for d in range(1, 6)],
        "EnvironmentVariables": {"PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"), "HOME": str(Path.home())},
        "StandardOutPath": str(logdir / "worklogger.log"),
        "StandardErrorPath": str(logdir / "worklogger.log"),
    }
    plist_path().write_bytes(plistlib.dumps(plist))
    subprocess.run(["launchctl", "unload", str(plist_path())], capture_output=True)
    subprocess.run(["launchctl", "load", str(plist_path())], check=True)
    print(f"installed: weekdays {hh:02d}:{mm:02d} → {plist_path()}")


def cmd_uninstall(cfg, args):
    subprocess.run(["launchctl", "unload", str(plist_path())], capture_output=True)
    plist_path().unlink(missing_ok=True)
    print("removed schedule")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config")
    sub = p.add_subparsers(dest="cmd")
    r = sub.add_parser("run")
    r.add_argument("--date", help="YYYY-MM-DD (single day)")
    r.add_argument("--since", type=int, help="days back to fill (default: config days_to_check_back)")
    r.add_argument("--force", action="store_true", help="regenerate existing days")
    r.add_argument("--publish", action="store_true", help="push the encrypted site to GitHub Pages afterwards")
    r.add_argument("--no-ai", action="store_true", help="skip Claude summaries")
    sub.add_parser("build")
    sp = sub.add_parser("set-password")
    sp.add_argument("--no-publish", action="store_true", help="don't re-encrypt and push the site yet")
    pb = sub.add_parser("publish")
    pb.add_argument("--set-secret", action="store_true", help="also store the password as the repo's WORKLOGGER_PASSWORD secret")
    s = sub.add_parser("serve")
    s.add_argument("--port", type=int)
    sub.add_parser("install-schedule")
    sub.add_parser("uninstall-schedule")
    args = p.parse_args()
    cfg = config.load(args.config)
    cmd = args.cmd or "run"
    if cmd == "run" and args.cmd is None:
        args = r.parse_args([])
    {"run": cmd_run, "serve": cmd_serve, "install-schedule": cmd_install, "uninstall-schedule": cmd_uninstall,
     "set-password": lambda c, a: publish.set_password(c, not a.no_publish), "publish": lambda c, a: publish.publish(c, a.set_secret), "build": lambda c, a: print(store.build_site(c) / "index.html")}[cmd](cfg, args)


if __name__ == "__main__":
    main()
