#!/usr/bin/env python3
"""Serve the dashboard and refresh data.json on a schedule.

Usage:  python app.py                 # http://localhost:8000, refresh every 6 hours
        PORT=8080 REFRESH_HOURS=1 python app.py

Standard library only. Needs refresh.py in the same folder.
A failed refresh is logged and never overwrites the last good data.json,
so 'last successful refresh' on the page only moves when a refresh really worked."""
import json, os, threading, time, http.server, socketserver
from datetime import datetime, timezone
import refresh

PORT = int(os.environ.get("PORT", 8000))
EVERY = float(os.environ.get("REFRESH_HOURS", 6)) * 3600
ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)

def refresh_once():
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        series = refresh.build()
    except Exception as e:
        print(f"[{now}] REFRESH FAILED: {e!r} (keeping previous data.json)", flush=True)
        return
    tmp = "data.json.tmp"
    with open(tmp, "w") as f:
        json.dump(dict(refreshed_at=now, indicators=series), f)
    os.replace(tmp, "data.json")  # atomic: the page never reads a half-written file
    print(f"[{now}] REFRESH OK, {len(series)} indicators", flush=True)
    for s in series:
        for k, v in s["series"].items():
            print(f"  {s['id']:6} {k:14} latest {v[-1][0]:8} = {v[-1][1]}", flush=True)

def loop():
    while True:
        refresh_once()
        time.sleep(EVERY)

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

if __name__ == "__main__":
    threading.Thread(target=loop, daemon=True).start()
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    with socketserver.ThreadingTCPServer(("", PORT), Quiet) as srv:
        print(f"Dashboard at http://localhost:{PORT}  (refreshing every {EVERY/3600:g} h)", flush=True)
        srv.serve_forever()
