"""Tables of The Encounter. The owner's rule for living guests is held here by triggers, so no screen, agent or script can go around it:
without a valid yes there is no face, no voice, no picture, no film and no release. A person not proven dead counts as living."""
from __future__ import annotations

# How much of the script may change after the guest's yes: share of all words, and share of the words put in the guest's mouth.
MAY_CHANGE, MAY_CHANGE_GUEST = .15, .10
# Steps that only read and write text. Every other step of an episode makes something, whatever it is called.
TEXT_STEPS = ("research", "script", "check", "recheck", "gate")

_NOW = "(julianday('now')-2440587.5)*86400.0"
_PODCAST = "EXISTS(SELECT 1 FROM shows s WHERE s.id=(SELECT show FROM films WHERE id={f}) AND s.format='podcasts')"
_ROOT = "(SELECT COALESCE(parent_id,id) FROM films WHERE id={f})"
_FREE = f"EXISTS(SELECT 1 FROM encounter_free x WHERE x.film_id={_ROOT})"
_LATEST = "(SELECT id FROM versions WHERE film_id={f} AND kind='{k}' ORDER BY number DESC LIMIT 1)"
_MAKES = f"NEW.status IN('running','done') AND NEW.name NOT IN{TEXT_STEPS} AND {_PODCAST.format(f='NEW.film_id')}"
_NO_YES = "nothing may be made or released: this guest has not given a valid yes"
_LOOK = (f"EXISTS(SELECT 1 FROM encounter_looks l JOIN encounter_guests g ON g.id=l.guest_id WHERE g.film_id={_ROOT.format(f='NEW.film_id')} AND l.status='approved' "
         "AND l.id=(SELECT MAX(id) FROM encounter_looks WHERE guest_id=g.id))")
_STATE = ("json_object('status',{r}.status,'email',{r}.email,'contact',{r}.contact,'face',{r}.face,'voice',{r}.voice,'script',{r}.script,'platforms',{r}.platforms,"
          "'rereleases',{r}.rereleases,'valid_until',{r}.valid_until,'evidence_id',{r}.evidence_id,'script_version_id',{r}.script_version_id)")

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS encounter_guests(id INTEGER PRIMARY KEY, key TEXT NOT NULL UNIQUE, name TEXT NOT NULL, field TEXT NOT NULL, who TEXT NOT NULL DEFAULT '',
  living INT NOT NULL DEFAULT 1 CHECK(living IN(0,1)), died TEXT NOT NULL DEFAULT '', died_source TEXT NOT NULL DEFAULT '',
  film_id INT UNIQUE REFERENCES films(id), paused_from TEXT NOT NULL DEFAULT '',
  CHECK(living=1 OR (died GLOB '[0-9][0-9][0-9][0-9]*' AND died_source LIKE 'http%')));
CREATE TABLE IF NOT EXISTS encounter_weeks(id TEXT PRIMARY KEY, sunday TEXT NOT NULL, round INT NOT NULL DEFAULT 1, guest_id INT UNIQUE REFERENCES encounter_guests(id),
  note TEXT NOT NULL DEFAULT '', note_seen INT NOT NULL DEFAULT 1, wish TEXT NOT NULL DEFAULT '', at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS encounter_candidates(week_id TEXT NOT NULL REFERENCES encounter_weeks(id), round INT NOT NULL, place INT NOT NULL,
  guest_id INT NOT NULL REFERENCES encounter_guests(id), why TEXT NOT NULL, topics TEXT NOT NULL, PRIMARY KEY(week_id,round,place), UNIQUE(week_id,round,guest_id));
CREATE TABLE IF NOT EXISTS encounter_jobs(id INTEGER PRIMARY KEY, kind TEXT NOT NULL CHECK(kind IN('guests','look')), week_id TEXT, guest_id INT,
  status TEXT NOT NULL DEFAULT 'queued' CHECK(status IN('queued','running','done','failed')), tries INT NOT NULL DEFAULT 0, error TEXT NOT NULL DEFAULT '',
  next_try REAL NOT NULL DEFAULT 0, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS encounter_looks(id INTEGER PRIMARY KEY, guest_id INT NOT NULL REFERENCES encounter_guests(id), plan TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'waiting' CHECK(status IN('waiting','approved','changes')), comment TEXT NOT NULL DEFAULT '', at REAL NOT NULL, decided_at REAL);
CREATE TABLE IF NOT EXISTS encounter_evidence(id INTEGER PRIMARY KEY, guest_id INT NOT NULL REFERENCES encounter_guests(id), name TEXT NOT NULL,
  type TEXT NOT NULL CHECK(type IN('eml','pdf','png','jpg')), path TEXT NOT NULL, sha256 TEXT NOT NULL, size INT NOT NULL, sender TEXT NOT NULL, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS encounter_permissions(guest_id INTEGER PRIMARY KEY REFERENCES encounter_guests(id), contact TEXT NOT NULL DEFAULT '', email TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'not_asked' CHECK(status IN('not_asked','waiting','approved','rejected')),
  face INT NOT NULL DEFAULT 0, voice INT NOT NULL DEFAULT 0, script INT NOT NULL DEFAULT 0, platforms TEXT NOT NULL DEFAULT '[]', rereleases INT NOT NULL DEFAULT 0,
  valid_until TEXT NOT NULL DEFAULT '' CHECK(valid_until IN('','none') OR date(valid_until)=valid_until),
  evidence_id INT REFERENCES encounter_evidence(id), script_version_id INT REFERENCES versions(id),
  new_yes_after REAL NOT NULL DEFAULT 0, changed_by TEXT NOT NULL DEFAULT 'system' CHECK(changed_by IN('owner','system')), what TEXT NOT NULL DEFAULT 'permission page made');
CREATE TABLE IF NOT EXISTS encounter_permission_history(id INTEGER PRIMARY KEY, guest_id INT NOT NULL, at REAL NOT NULL, by TEXT NOT NULL, what TEXT NOT NULL,
  before TEXT NOT NULL DEFAULT '', after TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS encounter_compared(version_id INT NOT NULL REFERENCES versions(id), yes_version_id INT NOT NULL REFERENCES versions(id),
  changed REAL NOT NULL, changed_guest REAL NOT NULL, PRIMARY KEY(version_id,yes_version_id));
CREATE TABLE IF NOT EXISTS encounter_last_looks(id INTEGER PRIMARY KEY, guest_id INT NOT NULL REFERENCES encounter_guests(id), version_id INT NOT NULL REFERENCES versions(id),
  answer TEXT NOT NULL CHECK(answer IN('yes','changes')), words TEXT NOT NULL CHECK(words<>''), at REAL NOT NULL);

CREATE VIEW IF NOT EXISTS encounter_free AS
 SELECT id guest_id, film_id, 0 living FROM encounter_guests WHERE living=0
 UNION ALL
 SELECT g.id, g.film_id, 1 FROM encounter_guests g JOIN encounter_permissions p ON p.guest_id=g.id JOIN encounter_evidence e ON e.id=p.evidence_id AND e.guest_id=g.id
  WHERE g.living=1 AND p.status='approved' AND p.email<>'' AND lower(e.sender)=lower(p.email) AND e.at>p.new_yes_after AND p.face=1 AND p.voice=1 AND p.script=1 AND p.platforms<>'[]'
  AND (p.valid_until='none' OR p.valid_until>=date('now','localtime'))
  AND (p.script_version_id={_LATEST.format(f='g.film_id', k='script')} OR EXISTS(SELECT 1 FROM encounter_compared m WHERE m.yes_version_id=p.script_version_id
   AND m.version_id={_LATEST.format(f='g.film_id', k='script')} AND m.changed<={MAY_CHANGE} AND m.changed_guest<={MAY_CHANGE_GUEST}));

CREATE TRIGGER IF NOT EXISTS encounter_living_stays BEFORE UPDATE ON encounter_guests WHEN (OLD.living=1 AND NEW.living=0) OR NEW.key<>OLD.key OR NEW.name<>OLD.name
 BEGIN SELECT RAISE(ABORT,'a guest who counts as living stays living'); END;
CREATE TRIGGER IF NOT EXISTS encounter_one_film BEFORE UPDATE ON encounter_guests WHEN OLD.film_id IS NOT NULL AND NEW.film_id IS NOT OLD.film_id
  AND (SELECT status FROM films WHERE id=OLD.film_id)<>'rejected'
 BEGIN SELECT RAISE(ABORT,'this guest already has an episode'); END;

CREATE TRIGGER IF NOT EXISTS encounter_make_new BEFORE INSERT ON steps WHEN {_MAKES} AND NOT {_FREE.format(f='NEW.film_id')} BEGIN SELECT RAISE(ABORT,'{_NO_YES}'); END;
CREATE TRIGGER IF NOT EXISTS encounter_make BEFORE UPDATE ON steps WHEN {_MAKES} AND NOT {_FREE.format(f='NEW.film_id')} BEGIN SELECT RAISE(ABORT,'{_NO_YES}'); END;
CREATE TRIGGER IF NOT EXISTS encounter_look_new BEFORE INSERT ON steps WHEN {_MAKES} AND {_FREE.format(f='NEW.film_id')} AND NOT {_LOOK} BEGIN SELECT RAISE(ABORT,'the owner has not approved face, outfit and voice'); END;
CREATE TRIGGER IF NOT EXISTS encounter_look BEFORE UPDATE ON steps WHEN {_MAKES} AND {_FREE.format(f='NEW.film_id')} AND NOT {_LOOK} BEGIN SELECT RAISE(ABORT,'the owner has not approved face, outfit and voice'); END;
CREATE TRIGGER IF NOT EXISTS encounter_final_file BEFORE INSERT ON versions WHEN NEW.kind='final' AND {_PODCAST.format(f='NEW.film_id')} AND NOT {_FREE.format(f='NEW.film_id')}
 BEGIN SELECT RAISE(ABORT,'{_NO_YES}'); END;
CREATE TRIGGER IF NOT EXISTS encounter_release BEFORE UPDATE ON films WHEN NEW.status IN('final_wait','approved','in_reserve','released') AND NEW.status<>OLD.status
  AND {_PODCAST.format(f='NEW.id')} AND NOT {_FREE.format(f='NEW.id')}
 BEGIN SELECT RAISE(ABORT,'{_NO_YES}'); END;
CREATE TRIGGER IF NOT EXISTS encounter_last_look BEFORE UPDATE ON films WHEN NEW.status IN('in_reserve','released') AND NEW.status<>OLD.status AND {_PODCAST.format(f='NEW.id')}
  AND EXISTS(SELECT 1 FROM encounter_guests WHERE film_id={_ROOT.format(f='NEW.id')} AND living=1)
  AND COALESCE((SELECT answer FROM encounter_last_looks WHERE version_id={_LATEST.format(f='NEW.id', k='final')} ORDER BY id DESC LIMIT 1),'')<>'yes'
 BEGIN SELECT RAISE(ABORT,'the guest has not had a last look at this film'); END;

CREATE TRIGGER IF NOT EXISTS encounter_look_start BEFORE INSERT ON encounter_looks WHEN NEW.status<>'waiting' BEGIN SELECT RAISE(ABORT,'a new look waits for the owner'); END;
CREATE TRIGGER IF NOT EXISTS encounter_look_fixed BEFORE UPDATE ON encounter_looks WHEN NEW.plan<>OLD.plan OR NEW.guest_id<>OLD.guest_id OR OLD.status<>'waiting'
 BEGIN SELECT RAISE(ABORT,'this look was already decided'); END;
CREATE TRIGGER IF NOT EXISTS encounter_permission_start BEFORE INSERT ON encounter_permissions WHEN NEW.status<>'not_asked' BEGIN SELECT RAISE(ABORT,'a permission starts as not asked'); END;
CREATE TRIGGER IF NOT EXISTS encounter_yes BEFORE UPDATE ON encounter_permissions WHEN NEW.status='approved' AND OLD.status<>'approved' AND NOT(
  OLD.status='waiting' AND NEW.changed_by='owner' AND NEW.script_version_id IS NOT NULL AND NEW.email<>''
  AND EXISTS(SELECT 1 FROM encounter_evidence e WHERE e.id=NEW.evidence_id AND e.guest_id=NEW.guest_id AND lower(e.sender)=lower(NEW.email) AND e.at>NEW.new_yes_after))
 BEGIN SELECT RAISE(ABORT,'only the owner can mark a permission as approved, after uploading a new reply from the official address'); END;
CREATE TRIGGER IF NOT EXISTS encounter_yes_fixed BEFORE UPDATE ON encounter_permissions WHEN NEW.status='approved' AND OLD.status='approved' AND (NEW.email<>OLD.email
  OR NEW.face<>OLD.face OR NEW.voice<>OLD.voice OR NEW.script<>OLD.script OR NEW.platforms<>OLD.platforms OR NEW.rereleases<>OLD.rereleases OR NEW.valid_until<>OLD.valid_until
  OR NEW.evidence_id IS NOT OLD.evidence_id OR NEW.script_version_id IS NOT OLD.script_version_id OR NEW.new_yes_after<OLD.new_yes_after)
 BEGIN SELECT RAISE(ABORT,'what was approved cannot be changed without a new approval'); END;
CREATE TRIGGER IF NOT EXISTS encounter_yes_time BEFORE UPDATE ON encounter_permissions WHEN NEW.new_yes_after<OLD.new_yes_after BEGIN SELECT RAISE(ABORT,'an old reply cannot be used again'); END;
CREATE TRIGGER IF NOT EXISTS encounter_history_new AFTER INSERT ON encounter_permissions
 BEGIN INSERT INTO encounter_permission_history(guest_id,at,by,what,after) VALUES(NEW.guest_id,{_NOW},NEW.changed_by,NEW.what,{_STATE.format(r='NEW')}); END;
CREATE TRIGGER IF NOT EXISTS encounter_history AFTER UPDATE ON encounter_permissions
 BEGIN INSERT INTO encounter_permission_history(guest_id,at,by,what,before,after) VALUES(NEW.guest_id,{_NOW},NEW.changed_by,NEW.what,{_STATE.format(r='OLD')},{_STATE.format(r='NEW')}); END;
CREATE TRIGGER IF NOT EXISTS encounter_history_file AFTER INSERT ON encounter_evidence
 BEGIN INSERT INTO encounter_permission_history(guest_id,at,by,what,after) VALUES(NEW.guest_id,{_NOW},'owner','file uploaded: '||NEW.name,json_object('evidence_id',NEW.id,'sender',NEW.sender,'sha256',NEW.sha256)); END;
""" + "".join(f"CREATE TRIGGER IF NOT EXISTS {t}_no_{w} BEFORE {op} ON {t} BEGIN SELECT RAISE(ABORT,'this record cannot be changed'); END;\n"
              for t, ops in (("encounter_evidence", "UD"), ("encounter_permission_history", "UD"), ("encounter_last_looks", "UD"), ("encounter_compared", "UD"),
                             ("encounter_permissions", "D"), ("encounter_guests", "D"), ("encounter_looks", "D"))
              for w, op in (("edit", "UPDATE"), ("delete", "DELETE")) if op[0] in ops)
