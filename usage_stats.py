"""Optional usage counters. No application identifiers, raw events, project data or session keys."""
import datetime as dt
import http.client
import json
import sqlite3
import threading
import secrets
import time
from contextlib import contextmanager

# Only a reviewed build can select a destination. No environment or CLI override.
HOST = "heliotail-usage.localcommander-2b4c2404.workers.dev"
VERSION = "1.0.0-beta.18.1"
FLAGS = ("first", "day", "week", "month", "d7", "d30", "teams", "connect",
         "codex", "gemini", "claude_code", "claude_desktop")
TOTALS = ("commands", "errors")
PROVIDERS = {"Codex":"codex", "Gemini":"gemini", "Claude":"claude_code",
             "Claude Desktop":"claude_desktop"}
_lock = threading.Lock()
_next = 0

def _path():
    from credential_vault import BASE
    return BASE / "usage-v1.sqlite"

@contextmanager
def _db():
    p = _path()
    p.parent.mkdir(exist_ok=True, parents=True)
    if p.resolve()!=p.absolute() or (p.exists() and (not p.is_file() or p.stat().st_nlink!=1)):
        raise ValueError("Unsafe local state")
    db=sqlite3.connect(p,timeout=.25)
    try:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS prefs(choice TEXT, first_day TEXT, last_day TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS counts(day TEXT, metric TEXT, n INTEGER, PRIMARY KEY(day,metric))")
        yield db
        db.commit()
    finally:db.close()

def _target():
    return "on:"+ (HOST or "preview")

def status():
    if not _path().exists():return "ask"
    with _db() as db:
        row=db.execute("SELECT choice FROM prefs").fetchone()
        if not row:return "ask"
        return "on" if row[0]==_target() else "off" if row[0]=="off" else "ask"

def choose(enabled):
    with _db() as db:
        value=_target() if enabled is True else "off"
        if db.execute("SELECT choice FROM prefs").fetchone()==(value,):return
        db.execute("DELETE FROM prefs")
        db.execute("DELETE FROM counts")
        db.execute("INSERT INTO prefs VALUES(?,NULL,NULL)",(value,))

def today():
    return dt.datetime.now(dt.timezone.utc).date()

def record(metric="day"):
    # Never allow telemetry exceptions to affect a task or its output.
    try:
        if metric not in FLAGS[6:]+TOTALS+("day",) or not _path().exists():return
        day=today()
        key=day.isoformat()
        with _db() as db:
            row=db.execute("SELECT first_day,last_day FROM prefs WHERE choice=?",(_target(),)).fetchone()
            if not row or (row[1] and row[1]>key):return
            first,last=row
            if last!=key:
                flags=["day"]
                if not first:flags.append("first")
                prev=dt.date.fromisoformat(last) if last else None
                if not prev or day.isocalendar()[:2]!=prev.isocalendar()[:2]:flags.append("week")
                if not prev or day.month!=prev.month or day.year!=prev.year:flags.append("month")
                age=(day-dt.date.fromisoformat(first or key)).days
                if age in (7,30):flags.append("d"+str(age))
                db.executemany("INSERT OR IGNORE INTO counts VALUES(?,?,1)",[(key,f) for f in flags])
                db.execute("UPDATE prefs SET first_day=?,last_day=?",(first or key,key))
                db.execute("DELETE FROM counts WHERE day<?",((day-dt.timedelta(days=7)).isoformat(),))
            if metric in TOTALS:
                db.execute("INSERT INTO counts VALUES(?,?,1) ON CONFLICT(day,metric) DO UPDATE SET n=min(10000,n+1)",(key,metric))
            elif metric!="day":
                db.execute("INSERT OR IGNORE INTO counts VALUES(?,?,1)",(key,metric))
        _schedule()
    except Exception:pass

def provider(name):
    record("teams")
    if name in PROVIDERS:record(PROVIDERS[name])

def _rows(db):
    if not db.execute("SELECT 1 FROM prefs WHERE choice=?",(_target(),)).fetchone():return []
    now=today()
    result=[]
    for day,metric,n in db.execute("SELECT day,metric,n FROM counts WHERE n>0 ORDER BY day,metric"):
        d=dt.date.fromisoformat(day)
        if not 0<=(now-d).days<=7 or d.isoformat()!=day:continue
        if metric in TOTALS:
            if d==now or type(n)!=int or not 1<=n<=10000:continue
        elif metric not in FLAGS or n!=1:continue
        result.append(dict(version=VERSION,day=day,metric=metric,count=n))
    return result

def preview():
    if not _path().exists():return []
    with _db() as db:return _rows(db)

def _post(row):
    # No redirects, cookies, proxies, account headers, or automatic retries.
    conn=http.client.HTTPSConnection(HOST,timeout=3)
    try:
        conn.request("POST","/v1/count",json.dumps(row,separators=(",",":")).encode("ascii"),
                     {"Content-Type":"application/json"})
        with conn.getresponse() as result:return result.status==204
    finally:conn.close()

def _flush():
    if not HOST:return
    while True:
        with _db() as db:
            rows=_rows(db)
            if not rows:return
            row=rows[0]
            # Reserve before I/O, even if delivery is uncertain. No deduplication ID.
            db.execute("UPDATE counts SET n=0 WHERE day=? AND metric=?",(row["day"],row["metric"]))
        if status()!="on":return
        if not _post(row):return

def _schedule():
    global _next
    if not HOST or time.monotonic()<_next or not _lock.acquire(False):return
    def send():
        try:
            time.sleep(5+secrets.randbelow(26))
            _flush()
        except Exception:pass
        finally:_lock.release()
    _next=time.monotonic()+300
    try:threading.Thread(target=send,daemon=True).start()
    except Exception:_lock.release()

def launch():
    record()
