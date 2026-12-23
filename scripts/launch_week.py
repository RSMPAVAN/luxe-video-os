"""The owner's first five films, given on 24 December 2026. Running it twice adds nothing twice.

The rows go in directly, not through the upload check, because these shows are not `ready` yet: their scripts can be written, their pictures cannot be made."""
from luxe.db import DB, event

SHOWS = [("explainers", "Explainers", "explainers"), ("animals", "Animal Stories", "animals"), ("potta_man", "POTTA MAN", "potta_man"), ("movie_reviews", "Movie Reviews", "movie_reviews")]
ROWS = [
    ("2026-12-25", "explainers", "Lord Shiva", "Tell one well-known story of Lord Shiva with full respect, as devotees know it, and name the text it comes from."),
    ("2026-12-26", "explainers", "Indian Railways", "One person's journey, not a list of facts."),
    ("2026-12-27", "animals", "Meet the four animals", "The first episode. Introduce the dog, cat, cow and buffalo through one small story, not one by one like a list."),
    ("2026-12-28", "potta_man", "Marriage pressure from relatives", "Satire on relatives who bully people about getting married. POTTA MAN is innocent and asks the question nobody asks."),
    ("2026-12-29", "movie_reviews", "Dada", "The 2023 Tamil film Dada with Kavin and Aparna Das, directed by Ganesh K Babu, in Telugu as Pa Pa. Never tell the ending."),
]
db = DB()
with db.tx() as c:
    for s in SHOWS:
        c.execute("INSERT OR IGNORE INTO shows(id,name,format) VALUES(?,?,?)", s)
    for d, show, topic, notes in ROWS:
        if not c.execute("SELECT 1 FROM calendar_rows WHERE date=? AND show=?", (d, show)).fetchone():
            c.execute("INSERT INTO calendar_rows(date,show,topic,languages,platforms,notes) VALUES(?,?,?,'Telugu+English','YouTube, Instagram',?)", (d, show, topic, notes))
            event(c, None, f"the owner planned {topic} for {d}")
print(db.all("SELECT date,show,topic FROM calendar_rows"))
