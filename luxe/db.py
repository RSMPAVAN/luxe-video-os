"""The database. The owner's rules are triggers here, so no screen, agent or script can go around them."""
from __future__ import annotations

import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from luxe.config import DATA, LIMITS

NEWS = ("post", "bulletin")
SCHEMA = f"""
CREATE TABLE IF NOT EXISTS shows(id TEXT PRIMARY KEY, name TEXT NOT NULL, format TEXT NOT NULL, look TEXT, voices TEXT, sample INT NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS calendar_rows(id INTEGER PRIMARY KEY, date TEXT NOT NULL, show TEXT NOT NULL, topic TEXT NOT NULL DEFAULT '',
  languages TEXT NOT NULL, platforms TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '', sample INT NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS films(id INTEGER PRIMARY KEY, kind TEXT NOT NULL CHECK(kind IN('film','post','bulletin')),
  row_id INT REFERENCES calendar_rows(id), show TEXT NOT NULL, title TEXT NOT NULL, language TEXT NOT NULL DEFAULT 'te',
  parent_id INT REFERENCES films(id), status TEXT NOT NULL CHECK(status IN('planned','idea_wait','writing','script_wait','producing',
  'final_wait','approved','in_reserve','released','rejected','expired','blocked')), due TEXT, round INT NOT NULL DEFAULT 1,
  plan TEXT NOT NULL DEFAULT '[]', careful TEXT NOT NULL DEFAULT '', blocked_why TEXT NOT NULL DEFAULT '',
  since REAL NOT NULL, sample INT NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS versions(id INTEGER PRIMARY KEY, film_id INT NOT NULL REFERENCES films(id), kind TEXT NOT NULL CHECK(kind IN('script','final')),
  number INT NOT NULL, path TEXT NOT NULL, sha256 TEXT NOT NULL, change_plan TEXT NOT NULL DEFAULT '', checks TEXT NOT NULL DEFAULT '[]',
  checks_ok INT NOT NULL DEFAULT 0, meta TEXT NOT NULL DEFAULT '{{}}', made_at REAL NOT NULL, UNIQUE(film_id,kind,number));
CREATE TABLE IF NOT EXISTS steps(id INTEGER PRIMARY KEY, film_id INT REFERENCES films(id), round INT NOT NULL, name TEXT NOT NULL,
  kind TEXT NOT NULL CHECK(kind IN('agent','work')), agent TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'queued'
  CHECK(status IN('queued','running','done','failed')), input TEXT NOT NULL DEFAULT '{{}}', output TEXT, tries INT NOT NULL DEFAULT 0,
  error TEXT NOT NULL DEFAULT '', started REAL, ended REAL, UNIQUE(film_id,round,name));
CREATE TABLE IF NOT EXISTS usage(id INTEGER PRIMARY KEY, step_id INT REFERENCES steps(id), film_id INT, at REAL NOT NULL, usd_estimate REAL,
  tokens INT, five_before REAL, five_after REAL, week_before REAL, week_after REAL);
CREATE TABLE IF NOT EXISTS claude_limit(id INT PRIMARY KEY CHECK(id=1), paused INT NOT NULL, kind TEXT, resets_at REAL, next_try REAL,
  since REAL, waits INT NOT NULL DEFAULT 0, five REAL, week REAL, five_resets REAL, week_resets REAL, seen REAL);
INSERT OR IGNORE INTO claude_limit(id,paused) VALUES(1,0);
CREATE TABLE IF NOT EXISTS approvals(id INTEGER PRIMARY KEY, film_id INT NOT NULL REFERENCES films(id), kind TEXT NOT NULL CHECK(kind IN('idea','script','final')),
  version_id INT NOT NULL REFERENCES versions(id), decision TEXT NOT NULL CHECK(decision IN('approve','rework','reject')), words TEXT NOT NULL DEFAULT '', at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS comments(id INTEGER PRIMARY KEY, version_id INT NOT NULL REFERENCES versions(id), t REAL, text TEXT NOT NULL,
  changes_words INT NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'open', change_made TEXT NOT NULL DEFAULT '', at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS sources(film_id INT NOT NULL REFERENCES films(id), number INT NOT NULL, title TEXT, link TEXT, claim TEXT, confidence TEXT, PRIMARY KEY(film_id,number));
CREATE TABLE IF NOT EXISTS ledger(id INTEGER PRIMARY KEY, film_id INT NOT NULL REFERENCES films(id), agent TEXT NOT NULL, service TEXT NOT NULL,
  units REAL NOT NULL, usd REAL NOT NULL CHECK(usd>0), at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, at REAL NOT NULL, film_id INT, what TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS results(film_id INT NOT NULL, platform TEXT NOT NULL, date TEXT NOT NULL, views INT, watch REAL, saves INT, PRIMARY KEY(film_id,platform,date));

CREATE TRIGGER IF NOT EXISTS films_start_planned BEFORE INSERT ON films WHEN NEW.status<>'planned'
 BEGIN SELECT RAISE(ABORT,'a new film starts as planned'); END;
CREATE TRIGGER IF NOT EXISTS need_script BEFORE UPDATE ON films WHEN NEW.kind<>'post' AND NEW.status IN('producing','final_wait') AND NOT EXISTS(
  SELECT 1 FROM approvals a WHERE a.kind='script' AND a.decision='approve' AND a.version_id=(SELECT id FROM versions
   WHERE film_id=COALESCE(NEW.parent_id,NEW.id) AND kind='script' ORDER BY number DESC LIMIT 1))
 BEGIN SELECT RAISE(ABORT,'the owner has not approved this script'); END;
CREATE TRIGGER IF NOT EXISTS need_final BEFORE UPDATE ON films WHEN NEW.status IN('approved','in_reserve','released') AND NOT EXISTS(
  SELECT 1 FROM approvals a JOIN versions v ON v.id=a.version_id WHERE a.kind='final' AND a.decision='approve' AND v.checks_ok=1 AND
   v.id=(SELECT id FROM versions WHERE film_id=NEW.id AND kind='final' ORDER BY number DESC LIMIT 1))
 BEGIN SELECT RAISE(ABORT,'the owner has not approved this film, or its checks did not pass'); END;
CREATE TRIGGER IF NOT EXISTS film_identity BEFORE UPDATE ON films WHEN NEW.kind<>OLD.kind OR NEW.parent_id IS NOT OLD.parent_id
 BEGIN SELECT RAISE(ABORT,'kind and parent are fixed'); END;
CREATE TRIGGER IF NOT EXISTS approval_only_when_waiting BEFORE INSERT ON approvals WHEN NEW.kind<>'idea' AND NOT EXISTS(
  SELECT 1 FROM films f WHERE f.id=NEW.film_id AND f.status=NEW.kind||'_wait' AND NEW.version_id=(SELECT id FROM versions
   WHERE film_id=f.id AND kind=NEW.kind ORDER BY number DESC LIMIT 1))
 BEGIN SELECT RAISE(ABORT,'this version is not waiting for a decision'); END;
CREATE TRIGGER IF NOT EXISTS budget BEFORE INSERT ON ledger WHEN EXISTS(SELECT 1 FROM films WHERE id=NEW.film_id AND kind IN('post','bulletin'))
  OR NEW.usd+(SELECT COALESCE(SUM(l.usd),0) FROM ledger l JOIN films f ON f.id=l.film_id WHERE COALESCE(f.parent_id,f.id)=
   (SELECT COALESCE(parent_id,id) FROM films WHERE id=NEW.film_id)) > {float(LIMITS['film_limit_usd'])}+1e-9
 BEGIN SELECT RAISE(ABORT,'over the cost limit'); END;
""" + "".join(f"""
CREATE TRIGGER IF NOT EXISTS {t}_no_{w} BEFORE {op} ON {t} BEGIN SELECT RAISE(ABORT,'{t} cannot be changed'); END;"""
              for t in ("approvals", "ledger", "versions", "events") for w, op in (("edit", "UPDATE"), ("delete", "DELETE")))


# 24 December 2026, the owner: news needs no approval. Only news, only when nothing is marked careful, and never written down as his own yes.
# The owner's two exceptions (docs/00_BIBLE.md): news that passed its checks, and a bulletin at its time after the anchor and copyright checks. Written new each time, so an old database gets the same rule.
NEWS_RULE = """
DROP TRIGGER IF EXISTS only_news_without_owner;
CREATE TRIGGER only_news_without_owner BEFORE INSERT ON approvals WHEN NEW.decided_by<>'owner' AND NOT (NEW.decision='approve' AND (
  (NEW.decided_by='checks' AND EXISTS(SELECT 1 FROM films WHERE id=NEW.film_id AND kind IN('post','bulletin') AND careful='')
   AND (NEW.kind='script' OR (NEW.kind='final' AND EXISTS(SELECT 1 FROM versions WHERE id=NEW.version_id AND checks_ok=1))))
  OR (NEW.decided_by='time rule' AND NEW.kind='final'
   AND EXISTS(SELECT 1 FROM films WHERE id=NEW.film_id AND kind='bulletin' AND careful='' AND due IS NOT NULL AND due<=strftime('%Y-%m-%d %H:%M','now','localtime'))
   AND EXISTS(SELECT 1 FROM versions v WHERE v.id=NEW.version_id AND v.checks_ok=1
    AND EXISTS(SELECT 1 FROM json_each(v.checks) WHERE lower(json_extract(value,'$.check')) LIKE 'anchor%' AND json_extract(value,'$.ok'))
    AND EXISTS(SELECT 1 FROM json_each(v.checks) WHERE lower(json_extract(value,'$.check')) LIKE 'copyright%' AND json_extract(value,'$.ok'))))))
 BEGIN SELECT RAISE(ABORT,'only the owner can approve this'); END;"""


class DB:
    def __init__(self, path: Path | None = None):
        self.path = Path(path or DATA / "luxe.db")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        c = self.connect()
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript(SCHEMA)
        if "decided_by" not in {r["name"] for r in c.execute("PRAGMA table_info(approvals)")}:
            c.execute("ALTER TABLE approvals ADD COLUMN decided_by TEXT NOT NULL DEFAULT 'owner'")
        if "wait_until" not in {r["name"] for r in c.execute("PRAGMA table_info(steps)")}:
            c.execute("ALTER TABLE steps ADD COLUMN wait_until REAL")
        if "trouble" not in {r["name"] for r in c.execute("PRAGMA table_info(steps)")}:
            c.execute("ALTER TABLE steps ADD COLUMN trouble TEXT NOT NULL DEFAULT ''")
        if "trouble" not in {r["name"] for r in c.execute("PRAGMA table_info(films)")}:
            from luxe import trouble
            c.execute("BEGIN IMMEDIATE")
            c.execute("ALTER TABLE films ADD COLUMN trouble TEXT NOT NULL DEFAULT ''")
            for r in c.execute("SELECT id, blocked_why FROM films WHERE status='blocked'").fetchall():      # films that stopped before the kinds were saved, read once
                w = r["blocked_why"]
                t = (trouble.checks(w.removeprefix("Checks failed: ").split(", ")) if w.startswith("Checks failed: ") else
                     {"class": "fix", "reason": w, "question": "Shall the crew try again? Press Try again.", "can_try_again": True} if "failed three times" in w else None)
                if t:
                    c.execute("UPDATE films SET trouble=? WHERE id=?", (js(t), r["id"]))
            c.execute("COMMIT")
        c.executescript(NEWS_RULE)
        from luxe import wings                      # here, because the wings use the database too
        for m in wings.modules():
            c.executescript(m.SCHEMA)
        c.close()
        from luxe.ops import store
        store.setup(self)                           # the day and month limits hold for every script, not only for the app

    def connect(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.path, timeout=20, isolation_level=None)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA synchronous=FULL")
        return c

    @contextmanager
    def tx(self):
        """Everything inside is saved together, or not at all."""
        c = self.connect()
        try:
            c.execute("BEGIN IMMEDIATE")
            yield c
            c.execute("COMMIT")
        except BaseException:
            if c.in_transaction:
                c.execute("ROLLBACK")
            raise
        finally:
            c.close()

    def all(self, sql: str, *a) -> list[dict]:
        c = self.connect()
        try:
            return [dict(r) for r in c.execute(sql, a)]
        finally:
            c.close()

    def one(self, sql: str, *a) -> dict | None:
        r = self.all(sql, *a)
        return r[0] if r else None


def event(c: sqlite3.Connection, film_id: int | None, what: str) -> None:
    c.execute("INSERT INTO events(at,film_id,what) VALUES(?,?,?)", (time.time(), film_id, what))


def js(x) -> str:
    return json.dumps(x, ensure_ascii=False)
