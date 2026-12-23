"""The owner's first films, given on 24 December 2026: a ten-part series, then the farm animals, POTTA MAN and a review. Lord Shiva and Indian Railways are on hold. Running it twice adds nothing twice.

The rows go in directly, not through the upload check, because these shows are not `ready` yet: their scripts can be written, their pictures cannot be made."""
from datetime import date, timedelta

from luxe.db import DB, event

SHOWS = [("kohinoor", "Kohinoor", "explainers"), ("animals", "Animal Stories", "animals"), ("potta_man", "POTTA MAN", "potta_man"), ("movie_reviews", "Movie Reviews", "movie_reviews")]
EPISODES = ["The turban", "The river", "The peacock throne", "The night in the tent", "The guard who became king", "The hole in the wall", "The guest", "The empty throne",
            "The boy who signed", "The last owner"]
ROWS = [((date(2026, 12, 25) + timedelta(n)).isoformat(), "kohinoor", f"Kohinoor {n + 1}: {e}", f"Episode {n + 1} of 10. Entertaining, not technical.") for n, e in enumerate(EPISODES)] + [
    ("2026-12-27", "animals", "Meet the four animals", "The first episode. Introduce the dog, cat, cow and buffalo through one small story, not one by one like a list."),
    ("2026-12-28", "potta_man", "Marriage pressure from relatives", "Satire on relatives who bully people about getting married. POTTA MAN is innocent and asks the question nobody asks."),
    ("2026-12-29", "movie_reviews", "Dada", "The 2023 Tamil film Dada with Kavin and Aparna Das, directed by Ganesh K Babu, in Telugu as Pa Pa. Never tell the ending."),
    ("2026-12-30", "animals", "The missing milk", "The milk pot is empty in the morning. The dog starts an investigation and suspects everybody."),
    ("2026-12-31", "potta_man", "New year resolution", "The last night of the year. Everyone makes promises for tomorrow, and he makes the biggest one."),
    ("2027-01-02", "animals", "The new umbrella", "Something black and strange stands in the yard. The cat says it is alive."),
    ("2027-01-03", "potta_man", "What will people say", "Everybody in the street does things only because of four people nobody has ever met. He goes to look for the four people."),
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
