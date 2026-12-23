"""Sample items for looking around: one test film to approve. Everything is marked as sample."""
from luxe import core, packs
from luxe.db import DB

db = DB()
with db.tx() as c:
    c.execute("INSERT OR IGNORE INTO shows(id,name,format,sample) VALUES('greybox','Grey box test','greybox',1)")
    c.execute("INSERT OR IGNORE INTO shows(id,name,format) VALUES('history','History of India','explainers')")
    c.execute("INSERT OR IGNORE INTO shows(id,name,format) VALUES('potta_man','POTTA MAN','potta_man')")
    if not c.execute("SELECT 1 FROM films WHERE sample=1").fetchone():
        i = core.new_film(c, kind="film", show="greybox", title="Sample: the monsoon", sample=True)
        core.start_round(c, i, "writing", packs.writing(core.film(c, i)), new_round=False)
        print("sample film", i)
