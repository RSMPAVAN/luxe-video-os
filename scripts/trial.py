"""A technical trial of the film maker with a small test scene. It is not a film: own database, no approval, never released.

python scripts/trial.py            continues where it stopped. Result: data/films/9000/
python scripts/trial.py camera     free: camera moves on the still pictures, no Colab. Movement and edit stay open for the real run."""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from luxe import core, production  # noqa: E402
from luxe.config import DATA, LIMITS  # noqa: E402
from luxe.db import DB, js  # noqa: E402

L = [("Dog", "Aagandi! Aa gadapa daggara evaro unnaru!", "ఆగండి! ఆ గడప దగ్గర ఎవరో ఉన్నారు!", "Stop! Somebody is there at the door!", "The dog stands stiff in the yard, staring at the house.", "urgent"),
     ("Cat", "Nuvve ra. Adi nee needa.", "నువ్వే రా. అది నీ నీడ.", "It's you. That is your own shadow.", "The cat lies on the front platform, eyes half closed.", "dry, slow"),
     ("Dog", "Naa needa intha peddaga untunda? Ayithe nenu chaala strong!", "నా నీడ ఇంత పెద్దగా ఉంటుందా? అయితే నేను చాలా స్ట్రాంగ్!", "Is my shadow this big? Then I am very strong!", "The dog looks at his long evening shadow and lifts his chest.", "proud"),
     ("Cow", "Nanna, jagratha. Cheekati paduthondi, lopaliki raa.", "నాన్నా, జాగ్రత్త. చీకటి పడుతోంది, లోపలికి రా.", "Careful, dear. It is getting dark, come inside.", "The cow turns her head to him, worried and kind.", "warm"),
     ("Dog", "Ayyo! Naa needa ekkadiki poyindi?", "అయ్యో! నా నీడ ఎక్కడికి పోయింది?", "Oh no! Where did my shadow go?", "The sun is gone. The dog turns around himself, searching.", "scared"),
     ("Buffalo", "Padukundi. Nuvvu kuda paduko.", "పడుకుంది. నువ్వు కూడా పడుకో.", "It went to sleep. You sleep too.", "The buffalo chews slowly beside the mud pool and does not even look.", "calm, slow")]
script = {"title": "Trial: the shadow", "sources": [], "lines": [dict(id=i, speaker=a, te=b, te_script=c, en=d, picture=e, feeling=g, factual=False, sources=[]) for i, (a, b, c, d, e, g) in enumerate(L, 1)]}
FREE = sys.argv[1:] == ["camera"]
if FREE:
    LIMITS["motion"] = "camera"
db, I = DB(DATA / "trial" / "luxe.db"), 9000
if not db.one("SELECT 1 FROM films"):
    with db.tx() as c:
        c.execute("INSERT INTO shows(id,name,format) VALUES('trial','Trial','animals')")
        c.execute("UPDATE films SET id=? WHERE id=?", (I, core.new_film(c, kind="film", show="trial", title=script["title"], due="2099-01-01", sample=True)))
        core.script_ready(c, I, script)
        for n, k, a in production.STEPS:
            c.execute("INSERT INTO steps(film_id,round,name,kind,agent) VALUES(?,1,?,?,?)", (I, n, k, a))
with db.tx() as c:
    f = core.film(c, I)
for s in db.all("SELECT * FROM steps WHERE film_id=? AND status<>'done' ORDER BY id", I):
    t = time.time()
    with db.tx() as c:
        c.execute("UPDATE steps SET tries=tries+1 WHERE id=?", (s["id"],))
    s["variant"] = s["tries"]
    s["tries"] += 1
    if s["kind"] == "agent":
        r = production.agent(db, f, s)
        if not r.ok:
            sys.exit(f"{s['name']}: {r.error}")
        out = r.data
    else:
        out = production.work(db, f, s)
    with db.tx() as c:
        c.execute("UPDATE steps SET status='done', output=? WHERE id=?", (js(out), s["id"]))
    print(f"{s['name']}: {time.time() - t:.0f} s  {json.dumps(out, ensure_ascii=False)[:1500]}", flush=True)
if FREE:
    with db.tx() as c:
        c.execute("UPDATE steps SET status='queued', output='{}', tries=0 WHERE film_id=? AND name IN ('motion','edit','checks')", (I,))
