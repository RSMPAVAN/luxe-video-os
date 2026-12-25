"""Every fault nobody expected, kept once with a count, so that the same one a thousand times is still one line."""
from __future__ import annotations

import hashlib
import logging
import re
import time
import traceback

from luxe.ops.logs import clean

log = logging.getLogger("luxe.faults")
MOST = 500                                                    # different faults kept; the oldest go first


def record(db, place: str, what: str | BaseException, film_id: int | None = None, detail: str = "", now: float | None = None) -> None:
    """Never raises: writing down a fault must not make a second one."""
    now = now or time.time()
    if isinstance(what, BaseException):
        detail = detail or "".join(traceback.format_exception(what)[-6:])
        what = f"{type(what).__name__}: {what}" if str(what) else type(what).__name__
    place, what, detail = clean(place, 120), clean(what, 400), clean(detail, 3000)
    # numbers and names in quotes differ from one time to the next, the fault is the same
    key = hashlib.sha256(re.sub(r"\d+|'[^']*'|\"[^\"]*\"", "#", f"{place}|{what}").encode()).hexdigest()[:24]
    try:
        with db.tx() as c:
            c.execute("""INSERT INTO ops_faults(key,place,what,detail,first,last,film_id,hour) VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(key) DO UPDATE SET
              n=n+1, last=excluded.last, what=excluded.what, detail=excluded.detail, film_id=excluded.film_id,
              in_hour=CASE WHEN excluded.last-hour<3600 THEN in_hour+1 ELSE 1 END, hour=CASE WHEN excluded.last-hour<3600 THEN hour ELSE excluded.last END""",
                      (key, place, what, detail, now, now, film_id, now))
            c.execute("DELETE FROM ops_faults WHERE id IN(SELECT id FROM ops_faults ORDER BY last DESC LIMIT -1 OFFSET ?)", (MOST,))
    except Exception:  # noqa: BLE001
        log.exception("a fault could not be saved")
