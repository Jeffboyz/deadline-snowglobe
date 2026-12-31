#!/usr/bin/env python3
"""Deadline Snowglobe — a personal agent that lives on a Fly.io Sprite.

Built for Fly.io Hack-mas 2026 (26 Dec 2026 - 1 Jan 2027 PST).

Why this agent exists
---------------------
Its owner works shifts and runs everything from a phone. Deadlines do not
fail because the work is hard; they fail because nobody surfaces the *one*
next action, with proof, before the clock runs out. This agent lives on a
persistent Sprite disk (SQLite survives sleep/restart), watches the owner's
deadlines, checks real GitHub activity through a Sprites connector, and
answers one question in ten seconds: "what is my next tap, and what proof
is still missing?"

Connector / secret model
------------------------
On a Sprite, GITHUB_CONNECTOR_BASE_URL points at the Sprites gateway, e.g.
  Sprites 2: http://sprite.internal/v1/gateway/github/<connection_id>
  Sprites 1: https://api.sprites.dev/v1/gateway/github/<connection_id>
The gateway attaches the stored GitHub credential. This code NEVER sends an
Authorization header and never holds a token, so code running inside the
Sprite cannot leak what it cannot see. For local development only, if the
env var is unset, it falls back to the public unauthenticated GitHub API and
labels itself "dev-public" everywhere it reports.

Stdlib only. No dependencies to install on the Sprite.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

APP_NAME = "Deadline Snowglobe"
PORT = int(os.environ.get("PORT", "8080"))
DB_PATH = os.environ.get("SNOWGLOBE_DB", str(Path(__file__).with_name("snowglobe.db")))
GITHUB_USER_DEFAULT = os.environ.get("GITHUB_USER", "Jeffboyz")
CONNECTOR_BASE = os.environ.get("GITHUB_CONNECTOR_BASE_URL", "").rstrip("/")
PUBLIC_GITHUB_API = "https://api.github.com"
HTTP_TIMEOUT = 8  # seconds; a hung connector must never hang the brief
CACHE_TTL = 300

_cache: dict[str, tuple[float, object]] = {}


# --------------------------------------------------------------------------
# Storage (Sprite disk: survives sleep and restart)
# --------------------------------------------------------------------------
def db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """CREATE TABLE IF NOT EXISTS tasks(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            deadline TEXT NOT NULL,
            proof_repo TEXT DEFAULT '',
            proof_demo TEXT DEFAULT '',
            proof_test TEXT DEFAULT '',
            status TEXT DEFAULT 'open',
            created_at TEXT NOT NULL)"""
    )
    return conn


def seed_if_empty(conn: sqlite3.Connection) -> None:
    """Seed one real task: this very hackathon, with its real deadline."""
    if conn.execute("SELECT COUNT(*) c FROM tasks").fetchone()["c"]:
        return
    conn.execute(
        "INSERT INTO tasks(title,deadline,created_at) VALUES(?,?,?)",
        (
            "Fly.io Hack-mas submission (this agent)",
            "2027-01-02T07:59:00+00:00",  # 1 Jan 23:59 PST = 2 Jan 14:59 WIB
            datetime.now(timezone.utc).isoformat(),
        ),
    )
    conn.commit()


# --------------------------------------------------------------------------
# Agent brain: urgency, proof, next action (deterministic, explainable)
# --------------------------------------------------------------------------
def parse_deadline(value: str) -> datetime:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def proof_gaps(task: dict) -> list[str]:
    gaps = []
    if not task.get("proof_repo"):
        gaps.append("public code repo link")
    if not task.get("proof_demo"):
        gaps.append("live demo link")
    if not task.get("proof_test"):
        gaps.append("real test / video / tx proof")
    return gaps


def urgency(task: dict, now: datetime) -> dict:
    """Score 0-100. Deadline pressure dominates; missing proof adds risk."""
    hours = (parse_deadline(task["deadline"]) - now).total_seconds() / 3600
    if task.get("status") == "done":
        return {"score": 0, "hours_left": round(hours, 1), "band": "done"}
    if hours < 0:
        score, band = 100, "OVERDUE"
    elif hours <= 24:
        score, band = 90, "today"
    elif hours <= 72:
        score, band = 70, "this-week"
    elif hours <= 168:
        score, band = 45, "soon"
    else:
        score, band = 20, "later"
    score = min(100, score + 3 * len(proof_gaps(task)))
    return {"score": score, "hours_left": round(hours, 1), "band": band}


def next_action(task: dict, now: datetime) -> str:
    gaps = proof_gaps(task)
    u = urgency(task, now)
    if u["band"] == "OVERDUE":
        return f"OVERDUE: submit or honestly close '{task['title']}' now."
    if gaps:
        return f"Add the missing proof for '{task['title']}': {gaps[0]}."
    if u["hours_left"] <= 24:
        return f"Proof complete and deadline <24h: submit '{task['title']}' now."
    return f"'{task['title']}' is proof-complete; re-check it tomorrow."


def build_brief(tasks: list[dict], github: dict, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    enriched = []
    for t in tasks:
        u = urgency(t, now)
        enriched.append({**t, **u, "proof_gaps": proof_gaps(t),
                         "next_action": next_action(t, now)})
    enriched.sort(key=lambda t: -t["score"])
    open_tasks = [t for t in enriched if t["status"] != "done"]
    return {
        "agent": APP_NAME,
        "generated_at": now.isoformat(),
        "connector_mode": github.get("mode", "unknown"),
        "headline": (open_tasks[0]["next_action"] if open_tasks
                     else "All clear. No open deadlines in the snow globe."),
        "counts": {
            "open": len(open_tasks),
            "overdue": sum(1 for t in open_tasks if t["band"] == "OVERDUE"),
            "due_24h": sum(1 for t in open_tasks if 0 <= t["hours_left"] <= 24),
            "proof_complete": sum(1 for t in open_tasks if not t["proof_gaps"]),
        },
        "tasks": enriched,
        "github": github,
    }


# --------------------------------------------------------------------------
# GitHub through the Sprites connector (key stays outside the Sprite)
# --------------------------------------------------------------------------
def connector_mode() -> str:
    return "sprites-connector" if CONNECTOR_BASE else "dev-public"


def github_base() -> str:
    return CONNECTOR_BASE or PUBLIC_GITHUB_API


def summarise_repos(repos: list[dict]) -> dict:
    repos = [r for r in repos if isinstance(r, dict) and r.get("name")]
    repos.sort(key=lambda r: r.get("pushed_at") or "", reverse=True)
    return {
        "repo_count_returned": len(repos),
        "recent": [
            {"name": r["name"], "pushed_at": r.get("pushed_at"),
             "open_issues": r.get("open_issues_count", 0),
             "url": r.get("html_url", "")}
            for r in repos[:5]
        ],
        "total_open_issues": sum(int(r.get("open_issues_count") or 0) for r in repos),
    }


def fetch_github(user: str) -> dict:
    """Real call. No Authorization header is ever sent by this code."""
    if not re.fullmatch(r"[A-Za-z0-9-]{1,39}", user or ""):
        return {"mode": connector_mode(), "user": user, "error": "invalid GitHub username"}
    key = f"gh:{user}:{connector_mode()}"
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < CACHE_TTL:
        return hit[1]  # type: ignore[return-value]
    url = (f"{github_base()}/users/{urllib.parse.quote(user)}/repos"
           "?per_page=30&sort=pushed")
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "User-Agent": "deadline-snowglobe-hackmas",
        # Deliberately NO Authorization: on a Sprite the connector gateway
        # attaches the credential; locally this is the public API.
    })
    try:
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
            payload = json.loads(resp.read().decode("utf-8", "replace"))
        result = {"mode": connector_mode(), "user": user, **summarise_repos(payload)}
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        # Graceful fallback: the brief still renders, the failure is named.
        result = {"mode": connector_mode(), "user": user,
                  "error": f"GitHub lookup failed ({type(exc).__name__}); "
                           "deadline brief below is unaffected."}
    _cache[key] = (time.time(), result)
    return result


# --------------------------------------------------------------------------
# Input validation (public demo URL = untrusted input)
# --------------------------------------------------------------------------
def validate_task(data: dict) -> tuple[dict | None, str | None]:
    title = str(data.get("title", "")).strip()
    if not 1 <= len(title) <= 140:
        return None, "title must be 1-140 characters"
    try:
        deadline = parse_deadline(str(data.get("deadline", "")).strip())
    except ValueError:
        return None, "deadline must be ISO-8601, e.g. 2027-01-02T14:59:00+07:00"
    clean = {"title": title, "deadline": deadline.isoformat()}
    for field in ("proof_repo", "proof_demo", "proof_test"):
        value = str(data.get(field, "")).strip()
        if value and not (value.startswith(("https://", "http://")) and len(value) <= 500):
            return None, f"{field} must be an http(s) URL"
        clean[field] = value
    return clean, None


# --------------------------------------------------------------------------
# HTTP surface
# --------------------------------------------------------------------------
INDEX = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Deadline Snowglobe</title><style>
body{font-family:system-ui,sans-serif;margin:0;background:#0b1d33;color:#eef6ff}
main{max-width:760px;margin:auto;padding:24px}
.globe{background:linear-gradient(#123a63,#0b1d33);border:3px solid #9fd8ff;
border-radius:50% 50% 18px 18px;padding:36px 28px;text-align:center}
h1{margin:0;font-size:2rem}.sub{opacity:.85}
.card{background:#12283f;border:1px solid #2b4a6b;border-radius:14px;padding:16px;margin:14px 0}
.band-OVERDUE{color:#ff7b7b}.band-today{color:#ffd166}
input,button{padding:10px;border-radius:8px;border:1px solid #2b4a6b;margin:4px 0;width:100%;box-sizing:border-box}
button{background:#ffd166;color:#231900;font-weight:700;cursor:pointer}
body.ugly{background:repeating-linear-gradient(45deg,#7a0c0c 0 28px,#0c6b2f 28px 56px,#e8d44d 56px 70px)}
body.ugly .globe,body.ugly .card{background:#fff8dc;color:#5b1a1a;border:4px dashed #c21807}
small{opacity:.8}</style></head><body><main>
<div class="globe"><h1>Deadline Snowglobe</h1>
<p class="sub">A personal agent living on a Fly.io Sprite. The GitHub key stays
outside the globe; the connector gateway carries it.</p>
<p id="headline"><strong>Loading your next tap...</strong></p>
<p><small id="meta"></small></p>
<button onclick="document.body.classList.toggle('ugly')">Toggle Ugly Sweater Mode</button></div>
<section id="tasks"></section>
<section class="card"><h2>GitHub activity (via connector)</h2><div id="github">Loading...</div></section>
<section class="card"><h2>Add a deadline</h2>
<input id="t" placeholder="Title"><input id="d" placeholder="2027-01-02T14:59:00+07:00">
<input id="r" placeholder="Proof: public repo URL (optional)">
<input id="v" placeholder="Proof: live demo URL (optional)">
<input id="x" placeholder="Proof: test/video/tx URL (optional)">
<button onclick="addTask()">Put it in the snow globe</button><p id="msg"></p></section>
</main><script>
const esc=s=>{const e=document.createElement('span');e.textContent=s??'';return e.innerHTML};
async function load(){const b=await (await fetch('/api/brief')).json();
document.getElementById('headline').textContent=b.headline;
document.getElementById('meta').textContent='connector mode: '+b.connector_mode+
' | open '+b.counts.open+' | overdue '+b.counts.overdue+' | due<24h '+b.counts.due_24h;
document.getElementById('tasks').innerHTML=b.tasks.map(t=>
`<article class="card"><h3>${esc(t.title)}</h3>
<p class="band-${esc(t.band)}"><strong>${esc(t.band)}</strong> - ${t.hours_left}h left - urgency ${t.score}/100</p>
<p>Next tap: ${esc(t.next_action)}</p>
<p><small>Missing proof: ${esc(t.proof_gaps.join(', ')||'none - proof complete')}</small></p></article>`).join('');
const g=b.github;document.getElementById('github').innerHTML=g.error?esc(g.error):
`<p>${esc(g.user)}: ${g.repo_count_returned} repos returned, ${g.total_open_issues} open issues.</p>`+
g.recent.map(r=>`<p><a href="${esc(r.url)}">${esc(r.name)}</a> <small>pushed ${esc(r.pushed_at||'')}</small></p>`).join('');}
async function addTask(){const body={title:t.value,deadline:d.value,proof_repo:r.value,proof_demo:v.value,proof_test:x.value};
const res=await fetch('/api/tasks',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
msg.textContent=res.ok?'Saved on the Sprite disk.':'Rejected: '+(await res.json()).error;if(res.ok)load();}
load();</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj: dict) -> None:
        self._send(code, json.dumps(obj, indent=2).encode(), "application/json")

    def do_GET(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/":
            self._send(200, INDEX.encode(), "text/html; charset=utf-8")
        elif parsed.path == "/health":
            self._json(200, {"ok": True, "agent": APP_NAME, "mode": connector_mode()})
        elif parsed.path == "/api/brief":
            user = urllib.parse.parse_qs(parsed.query).get(
                "github", [GITHUB_USER_DEFAULT])[0]
            conn = db(); seed_if_empty(conn)
            tasks = [dict(r) for r in conn.execute("SELECT * FROM tasks ORDER BY deadline")]
            conn.close()
            self._json(200, build_brief(tasks, fetch_github(user)))
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        if urllib.parse.urlparse(self.path).path != "/api/tasks":
            return self._json(404, {"error": "not found"})
        try:
            length = min(int(self.headers.get("Content-Length", 0)), 8192)
            data = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, TypeError):
            return self._json(400, {"error": "body must be JSON"})
        clean, err = validate_task(data if isinstance(data, dict) else {})
        if err:
            return self._json(400, {"error": err})
        conn = db(); seed_if_empty(conn)
        cur = conn.execute(
            "INSERT INTO tasks(title,deadline,proof_repo,proof_demo,proof_test,created_at)"
            " VALUES(?,?,?,?,?,?)",
            (clean["title"], clean["deadline"], clean["proof_repo"],
             clean["proof_demo"], clean["proof_test"],
             datetime.now(timezone.utc).isoformat()))
        conn.commit(); conn.close()
        self._json(201, {"id": cur.lastrowid, **clean})

    def log_message(self, *args) -> None:  # keep Sprite logs clean
        pass


def main() -> None:
    conn = db(); seed_if_empty(conn); conn.close()
    print(f"{APP_NAME} on 0.0.0.0:{PORT} mode={connector_mode()} db={DB_PATH}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
