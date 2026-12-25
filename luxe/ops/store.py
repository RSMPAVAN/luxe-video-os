"""The tables of luxe/ops, and the money limits for a day and a month as a rule in the database."""
from __future__ import annotations

import json
import time

from luxe.config import LIMITS

SCHEMA = """
CREATE TABLE IF NOT EXISTS ops_state(key TEXT PRIMARY KEY, value TEXT NOT NULL, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS ops_jobs(name TEXT PRIMARY KEY, ok INT, last REAL, tried REAL, note TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS ops_faults(id INTEGER PRIMARY KEY, key TEXT NOT NULL UNIQUE, place TEXT NOT NULL, what TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '',
  n INT NOT NULL DEFAULT 1, first REAL NOT NULL, last REAL NOT NULL, film_id INT, hour REAL NOT NULL, in_hour INT NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS ops_alerts(id INTEGER PRIMARY KEY, key TEXT NOT NULL, level TEXT NOT NULL CHECK(level IN('watch','problem')), what TEXT NOT NULL,
  todo TEXT NOT NULL, since REAL NOT NULL, ended REAL, told REAL);
CREATE UNIQUE INDEX IF NOT EXISTS ops_alerts_open ON ops_alerts(key) WHERE ended IS NULL;
CREATE TABLE IF NOT EXISTS ops_speed(at REAL NOT NULL, name TEXT NOT NULL, seconds REAL NOT NULL, ok INT NOT NULL);
CREATE INDEX IF NOT EXISTS ops_speed_at ON ops_speed(at);
CREATE TABLE IF NOT EXISTS ops_calls(id INTEGER PRIMARY KEY, at REAL NOT NULL, film_id INT, step_id INT, model TEXT NOT NULL, tokens INT, usd_estimate REAL, seconds REAL,
  ok INT NOT NULL, error TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS ops_evals(id INTEGER PRIMARY KEY, at REAL NOT NULL, passed INT NOT NULL, total INT NOT NULL, detail TEXT NOT NULL);
"""


def _cap(name: str, span: str, words: str, limit: float) -> tuple[str, str]:
    return name, (f"CREATE TRIGGER {name} BEFORE INSERT ON ledger WHEN NEW.usd+(SELECT COALESCE(SUM(usd),0) FROM ledger WHERE strftime('{span}',at,'unixepoch','localtime')="
                  f"strftime('{span}',NEW.at,'unixepoch','localtime')) > {float(limit)}+1e-9\n BEGIN SELECT RAISE(ABORT,'over the cost limit of the {words}'); END")


def setup(db) -> None:
    """Safe to call again. The two limits are rewritten when the number in config/limits.yaml changed."""
    with db.tx() as c:
        for q in filter(str.strip, SCHEMA.split(";")):
            c.execute(q)
        for name, sql in (_cap("budget_day", "%Y-%m-%d", "day", LIMITS.get("day_limit_usd", 0)), _cap("budget_month", "%Y-%m", "month", LIMITS.get("month_limit_usd", 0))):
            old = c.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND name=?", (name,)).fetchone()
            if not old or old[0] != sql:
                c.execute(f"DROP TRIGGER IF EXISTS {name}")
                c.execute(sql)


def get(db, key: str, other=None):
    r = db.one("SELECT value FROM ops_state WHERE key=?", key)
    return json.loads(r["value"]) if r else other


def put(c, key: str, value) -> None:
    c.execute("INSERT INTO ops_state VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value, at=excluded.at", (key, json.dumps(value), time.time()))
