"""The News Desk's own tables, in the same database as the core."""
from __future__ import annotations

from pathlib import Path

import yaml

from luxe.db import DB

HERE = Path(__file__).parent
SCHEMA = """
CREATE TABLE IF NOT EXISTS news_feeds(id TEXT PRIMARY KEY, etag TEXT, modified TEXT, next_at REAL NOT NULL DEFAULT 0, checked REAL, ok INT,
  note TEXT NOT NULL DEFAULT '', fails INT NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS news_stories(id INTEGER PRIMARY KEY, title TEXT NOT NULL, area TEXT NOT NULL DEFAULT 'india', score INT NOT NULL DEFAULT 0,
  political INT NOT NULL DEFAULT 0, careful TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'watching' CHECK(status IN('watching','verified','blocked')),
  why TEXT NOT NULL DEFAULT '', held_with INT NOT NULL DEFAULT 0, film_id INT REFERENCES films(id), first_at REAL NOT NULL, updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS news_items(id INTEGER PRIMARY KEY, feed TEXT NOT NULL, guid TEXT NOT NULL, title TEXT NOT NULL, link TEXT NOT NULL,
  summary TEXT NOT NULL DEFAULT '', at REAL NOT NULL, got REAL NOT NULL, agency TEXT NOT NULL DEFAULT '', story_id INT REFERENCES news_stories(id), UNIQUE(feed,guid));
CREATE INDEX IF NOT EXISTS news_items_story ON news_items(story_id);
CREATE INDEX IF NOT EXISTS news_items_at ON news_items(at);
CREATE TABLE IF NOT EXISTS news_story_log(id INTEGER PRIMARY KEY, story_id INT NOT NULL REFERENCES news_stories(id), at REAL NOT NULL, title TEXT NOT NULL, what TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS news_claims(id INTEGER PRIMARY KEY, story_id INT NOT NULL REFERENCES news_stories(id), film_id INT NOT NULL REFERENCES films(id),
  round INT NOT NULL, number INT NOT NULL, claim TEXT NOT NULL, kind TEXT NOT NULL, item_id INT NOT NULL REFERENCES news_items(id), link TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS news_corrections(id INTEGER PRIMARY KEY, film_id INT NOT NULL REFERENCES films(id), at REAL NOT NULL, wrong TEXT NOT NULL,
  note_te TEXT NOT NULL DEFAULT '', said_in INT REFERENCES films(id));
CREATE TABLE IF NOT EXISTS news_lineups(film_id INT NOT NULL REFERENCES films(id), pos INT NOT NULL, part TEXT NOT NULL, story_id INT NOT NULL REFERENCES news_stories(id),
  seconds INT NOT NULL, PRIMARY KEY(film_id,pos));
CREATE TABLE IF NOT EXISTS news_majors(film_id INTEGER PRIMARY KEY REFERENCES films(id), story_id INT NOT NULL REFERENCES news_stories(id), at REAL NOT NULL, left_out INT NOT NULL DEFAULT 0);

-- The owner, 25 December 2026: a bulletin goes out at its time when he does not answer, but only after the anchor and the copyright check,
-- and never when he said no or wrote a comment. Kept here, so that no code can go around it.
CREATE TRIGGER IF NOT EXISTS bulletin_time_rule BEFORE INSERT ON approvals WHEN NEW.kind='final' AND NEW.decided_by<>'owner' AND NEW.decision='approve'
  AND EXISTS(SELECT 1 FROM films WHERE id=NEW.film_id AND kind='bulletin') BEGIN
 SELECT RAISE(ABORT,'the bulletin did not pass the anchor check and the copyright check') WHERE (SELECT COUNT(DISTINCT json_extract(j.value,'$.check')) FROM versions v, json_each(v.checks) j
  WHERE v.id=NEW.version_id AND json_extract(j.value,'$.check') IN('anchor','copyright') AND json_extract(j.value,'$.ok'))<2;
 SELECT RAISE(ABORT,'the owner said no or wrote a comment, so this bulletin needs his yes') WHERE EXISTS(SELECT 1 FROM approvals WHERE film_id=NEW.film_id AND decided_by='owner' AND decision<>'approve');
 SELECT RAISE(ABORT,'it is not yet time for this bulletin') WHERE COALESCE((SELECT due FROM films WHERE id=NEW.film_id),'9')>strftime('%Y-%m-%d %H:%M',NEW.at,'unixepoch','localtime');
 SELECT RAISE(ABORT,'it was ready late, so the owner first has half an hour to answer') WHERE NEW.at<(SELECT made_at FROM versions WHERE id=NEW.version_id)+1800;
 SELECT RAISE(ABORT,'it is too late for this news') WHERE strftime('%Y-%m-%d %H:%M',NEW.at-10800,'unixepoch','localtime')>(SELECT due FROM films WHERE id=NEW.film_id);
END;
CREATE TRIGGER IF NOT EXISTS bulletin_checks_always BEFORE UPDATE ON films WHEN NEW.kind='bulletin' AND NEW.status IN('approved','in_reserve','released') AND (SELECT COUNT(DISTINCT json_extract(j.value,'$.check'))
  FROM versions v, json_each(v.checks) j WHERE v.id=(SELECT id FROM versions WHERE film_id=NEW.id AND kind='final' ORDER BY number DESC LIMIT 1) AND json_extract(j.value,'$.check') IN('anchor','copyright') AND json_extract(j.value,'$.ok'))<2
 BEGIN SELECT RAISE(ABORT,'a bulletin needs a passed anchor check and a passed copyright check'); END;
"""
PARTS = [("main", 70), ("andhra", 55), ("telangana", 55), ("india", 45), ("world", 35)]     # seconds of a bulletin, from section 4 of the design
OPENING, CLOSE = 25, 15
SHOWS = (("news", "News Desk", "news"), ("bulletin", "News Bulletin", "news_bulletin"))


def config() -> dict:
    return yaml.safe_load((HERE / "config.yaml").read_text())


def feeds() -> list[dict]:
    return yaml.safe_load((HERE / "feeds.yaml").read_text())["feeds"]


def setup(db: DB) -> None:
    c = db.connect()
    try:
        c.executescript(SCHEMA)
        if "held_with" not in {r["name"] for r in c.execute("PRAGMA table_info(news_stories)")}:    # a database from before this column
            c.execute("ALTER TABLE news_stories ADD COLUMN held_with INT NOT NULL DEFAULT 0")
        for s in SHOWS:
            c.execute("INSERT OR IGNORE INTO shows(id,name,format) VALUES(?,?,?)", s)
    finally:
        c.close()
