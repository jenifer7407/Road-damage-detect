import sqlite3
from contextlib import closing
import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL,
 password TEXT NOT NULL, is_admin INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS events(
 id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
 damage_type TEXT NOT NULL, confidence REAL, severity TEXT, source TEXT,
 lat REAL, lon REAL, simulated INTEGER DEFAULT 0,
 created TEXT DEFAULT (datetime('now','localtime')));
"""

def _run(sql, args=()):
    with closing(sqlite3.connect(config.DATABASE, timeout=10)) as con:
        con.row_factory = sqlite3.Row
        with con:
            cur = con.execute(sql, args)
            return [dict(r) for r in cur.fetchall()]

query = execute = _run

def init_db():
    with closing(sqlite3.connect(config.DATABASE)) as con:
        con.executescript(SCHEMA)

def stats(uid=None):
    where, args = ("AND user_id=?", (uid,)) if uid else ("", ())
    base = f"FROM events WHERE simulated=0 {where}"
    s = _run(f"""SELECT COUNT(*) total,
        COALESCE(SUM(damage_type='Pothole'),0) potholes,
        COALESCE(SUM(damage_type LIKE '%Crack'),0) cracks,
        COALESCE(SUM(severity='High'),0) high {base}""", args)[0]
    s["chart"] = _run(f"SELECT damage_type t, COUNT(*) n {base} GROUP BY t", args)
    return s
