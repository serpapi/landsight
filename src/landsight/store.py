"""Everything landsight remembers, in one SQLite file: searches, the jobs they found, grades, your profile, and your funnel."""

import hashlib
import json
import sqlite3
import threading
import time

from .grade import VERSION
from .paths import DB, HOME

SCHEMA = """
create table if not exists searches (id integer primary key, q text, location text, country text, created real,
  state text, stage text, done int, total int, note text, sources text, calls int, cached int, error text);
create table if not exists jobs (search_id int, id text, data text, primary key (search_id, id));
create table if not exists grades (job_id text, key text, data text, created real, primary key (job_id, key));
create table if not exists kv (k text primary key, v text);
create table if not exists funnel (job_id text primary key, stage text, channel text, interest int, follow_up text,
  notes text, events text, job text, updated real);
create table if not exists passes (job_id text primary key, reason text, created real);
"""

STAGES = ["watching", "open", "drafted", "sent", "replied", "interviewing", "offer", "closed"]
CHANNELS = ["posting", "direct", "referral"]
PROFILE = {"cv_text": "", "cv_name": "", "wishes": [], "places": [], "remote_ok": True, "pay_target": None, "pay_floor": None, "eligibility": {}, "hidden_companies": []}

_lock = threading.Lock()
_db = None


def db():
    global _db
    if _db is None:
        HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
        _db = sqlite3.connect(DB, check_same_thread=False)
        _db.row_factory = sqlite3.Row
        _db.executescript(SCHEMA)
        have = {c[1] for c in _db.execute("pragma table_info(searches)")}
        for col, kind in (("pages", "int"), ("places", "text"), ("remote", "int")):
            if col not in have:
                _db.execute(f"alter table searches add column {col} {kind}")
    return _db


def run(sql, *args):
    with _lock:
        cur = db().execute(sql, args)
        db().commit()
        return cur


def rows(sql, *args):
    with _lock:
        return [dict(r) for r in db().execute(sql, args).fetchall()]


def get_kv(k, default):
    r = rows("select v from kv where k = ?", k)
    return {**default, **json.loads(r[0]["v"])} if r and isinstance(default, dict) else (json.loads(r[0]["v"]) if r else default)


def set_kv(k, v):
    run("insert into kv (k, v) values (?, ?) on conflict (k) do update set v = excluded.v", k, json.dumps(v))


def profile():
    return get_kv("profile", PROFILE)


def save_profile(**kv):
    set_kv("profile", {**profile(), **kv})


def grade_key(p):
    """Grades depend on the CV, the wording of each wish, where you can work and the grader's version; a wish's kind (want, avoid...) only changes the weighting."""
    basis = f"v{VERSION}\n" + p["cv_text"] + "\n" + json.dumps(sorted((w["id"], w["text"]) for w in p["wishes"])) + json.dumps(p.get("eligibility") or {}, sort_keys=True)
    return hashlib.sha1(basis.encode()).hexdigest()[:12]


def new_search(q, location, country, pages=None, places=None, remote=False):
    """`pages` caps how many pages each board is read (None reads every page); `places` are the typed places and groups."""
    return run("insert into searches (q, location, country, created, state, stage, done, total, note, sources, calls, cached, pages, places, remote) "
               "values (?, ?, ?, ?, 'running', 'search', 0, 0, '', '[]', 0, 0, ?, ?, ?)", q, location, country, time.time(), pages,
               json.dumps(places) if places else None, int(remote)).lastrowid


def update_search(sid, **kv):
    if "sources" in kv:
        kv["sources"] = json.dumps(kv["sources"])
    run(f"update searches set {', '.join(f'{k} = ?' for k in kv)} where id = ?", *kv.values(), sid)


def search(sid):
    r = rows("select * from searches where id = ?", sid)
    if not r:
        return None
    return {**r[0], "sources": json.loads(r[0]["sources"] or "[]"), "places": json.loads(r[0]["places"] or "null")}


def searches():
    return [{**r, "sources": json.loads(r["sources"] or "[]")} for r in rows("select * from searches order by id desc")]


def save_jobs(sid, jobs):
    with _lock:
        db().executemany("insert or replace into jobs (search_id, id, data) values (?, ?, ?)", [(sid, j["id"], json.dumps(j)) for j in jobs])
        db().commit()


def jobs(sid):
    return [json.loads(r["data"]) for r in rows("select data from jobs where search_id = ?", sid)]


def job(job_id):
    r = rows("select data from jobs where id = ? order by search_id desc limit 1", job_id)
    return json.loads(r[0]["data"]) if r else None


def save_grade(job_id, key, g):
    run("insert or replace into grades (job_id, key, data, created) values (?, ?, ?, ?)", job_id, key, json.dumps(g), time.time())


def grades(key):
    return {r["job_id"]: json.loads(r["data"]) for r in rows("select job_id, data from grades where key = ?", key)}


def funnel():
    return [{**r, "events": json.loads(r["events"] or "[]"), "job": json.loads(r["job"] or "{}")} for r in rows("select * from funnel order by updated desc")]


def track(job_id, stage=None, **kv):
    """Put a job in the funnel or move it; every move is a dated event on its timeline."""
    have = rows("select * from funnel where job_id = ?", job_id)
    now = time.time()
    if not have:
        j = job(job_id) or {}
        snapshot = {k: j.get(k) for k in ("title", "company", "location", "mode", "pay", "routes", "board", "logo")}
        run("insert into funnel (job_id, stage, channel, interest, follow_up, notes, events, job, updated) values (?, ?, 'posting', 3, null, '', ?, ?, ?)",
            job_id, stage or "watching", json.dumps([{"t": now, "stage": stage or "watching"}]), json.dumps(snapshot), now)
        have = rows("select * from funnel where job_id = ?", job_id)
    row = have[0]
    events = json.loads(row["events"] or "[]")
    if stage and stage != row["stage"]:
        events.append({"t": now, "stage": stage})
    fields = {k: v for k, v in kv.items() if k in ("channel", "interest", "follow_up", "notes")}
    if "note_event" in kv:
        events.append({"t": now, "note": kv["note_event"]})
    run(f"update funnel set stage = ?, events = ?, updated = ?{''.join(f', {k} = ?' for k in fields)} where job_id = ?",
        stage or row["stage"], json.dumps(events), now, *fields.values(), job_id)


def untrack(job_id):
    run("delete from funnel where job_id = ?", job_id)


def tracked():
    return {r["job_id"]: r["stage"] for r in rows("select job_id, stage from funnel")}


def pass_job(job_id, reason):
    run("insert or replace into passes (job_id, reason, created) values (?, ?, ?)", job_id, reason, time.time())


def unpass(job_id):
    run("delete from passes where job_id = ?", job_id)


def passes():
    return {r["job_id"]: r["reason"] for r in rows("select job_id, reason from passes")}


def runs(sid):
    return get_kv(f"runs:{sid}", [])


def gone(job, runs):
    """No board listed the job in the latest read of its search, and every board that had listed it was read."""
    return bool(runs and job.get("last_seen") and job["last_seen"] < runs[-1]["t"] and job.get("unchecked", 0) < runs[-1]["t"])


def add_run(sid, t, new=None):
    set_kv(f"runs:{sid}", runs(sid) + [{"t": t, "new": new}])
