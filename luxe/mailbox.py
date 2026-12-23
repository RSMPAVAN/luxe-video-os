"""The approval list by email, for when the owner is not at the Mac. He answers yes, no, or with comments.

It only ever writes to his own address and reads only answers that carry a secret code, sent out once per version.
The address and the Gmail app password are in .env (LUXE_EMAIL, LUXE_EMAIL_PASSWORD), put there by `Connect email.command`."""
from __future__ import annotations

import email
import html
import imaplib
import json
import re
import secrets
import smtplib
import time
from email.message import EmailMessage
from email.policy import default
from email.utils import make_msgid, parseaddr
from pathlib import Path

from luxe import core, ff
from luxe.config import DATA, ROOT
from luxe.db import DB, event

SCHEMA = """CREATE TABLE IF NOT EXISTS mails(id INTEGER PRIMARY KEY, version_id INT NOT NULL UNIQUE REFERENCES versions(id), film_id INT NOT NULL, code TEXT NOT NULL UNIQUE,
 message_id TEXT NOT NULL, sent REAL NOT NULL, answered REAL);
CREATE TABLE IF NOT EXISTS mails_seen(message_id TEXT PRIMARY KEY, at REAL NOT NULL);"""
YES = {"yes", "y", "ok", "okay", "approve", "approved", "aprove", "aproved", "approve it", "yes approve", "yes approved", "go", "go ahead", "avunu", "sare", "అవును", "సరే"}
NO = {"no", "reject", "rejected"}
EVERY, MOST = 60, 18_000_000                                 # seconds between looks; Gmail takes 25 MB with its encoding
_last = [0.0]


def settings() -> dict | None:
    p = ROOT / ".env"
    if not p.exists():
        return None
    d = dict(x.split("=", 1) for x in p.read_text().splitlines() if "=" in x and not x.startswith("#"))
    d = {k.strip(): v.strip().strip("\"'") for k, v in d.items()}
    return {"address": d["LUXE_EMAIL"], "password": d["LUXE_EMAIL_PASSWORD"].replace(" ", "")} if d.get("LUXE_EMAIL") and d.get("LUXE_EMAIL_PASSWORD") else None


class Gmail:
    def __init__(self, address: str, password: str):
        self.address, self.password = address, password

    def send(self, m: EmailMessage) -> None:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as s:
            s.login(self.address, self.password)
            s.send_message(m, from_addr=self.address, to_addrs=[self.address])

    def answers(self, codes: list[str]) -> list[EmailMessage]:
        """Every message with one of the codes in its subject. The mailbox is opened read only: nothing in it is changed."""
        out = []
        with imaplib.IMAP4_SSL("imap.gmail.com", timeout=60) as i:
            i.login(self.address, self.password)
            box = next((re.search(r'"([^"]+)"\s*$', x.decode())[0].strip() for x in i.list()[1] if b"\\All" in x), "INBOX")
            i.select(box, readonly=True)
            for code in codes:
                for n in i.search(None, "SUBJECT", f'"{code}"')[1][0].split():
                    out.append(email.message_from_bytes(i.fetch(n, "(BODY.PEEK[])")[1][0][1], policy=default))
        return out


# -- writing to him ------------------------------------------------------------------------------------------
HOW = ("Answer this email with one of these:\n"
       "  yes              approve it\n"
       "  no               reject it\n"
       "  or your comments, in your own words. The crew changes it and sends you the new version.\n")


def _script(v: dict) -> str:
    x = json.loads((DATA / v["path"]).read_text())
    lines = [f"{n['id']}. {n.get('speaker', '')}{' (' + n['feeling'] + ')' if n.get('feeling') else ''}\n   {n['te']}\n   {n['en']}" + (f"\n   We see: {n['picture']}" if n.get("picture") else "")
             for n in x["lines"]]
    links = [f"{s['number']}. {s['claim']}\n   {s['link']}" for s in x.get("sources", []) if s.get("link")]
    return "\n\n".join(lines) + ("\n\nSources\n" + "\n".join(links) if links else "")


def _preview(v: dict) -> Path | None:
    src = DATA / v["path"]
    if src.suffix.lower() in (".png", ".jpg", ".jpeg"):
        return src if src.stat().st_size < MOST else None
    p = src.with_name(f"{src.stem}_email.mp4")
    if not p.exists():
        t = p.with_suffix(".part.mp4")
        ff.run("-i", src, "-vf", "scale='if(gt(iw,ih),960,540)':-2", "-c:v", "libx264", "-crf", 27, "-maxrate", "1500k", "-bufsize", "3000k", "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", t)
        t.replace(p)
    return p if p.stat().st_size < MOST else None


def compose(db: DB, f: dict, v: dict, code: str, address: str) -> EmailMessage:
    m, script = EmailMessage(), v["kind"] == "script"
    m["From"], m["To"], m["Message-ID"] = f"LUXE STUDIOS <{address}>", address, make_msgid(domain="luxe.local")
    m["Subject"] = f"{'Script' if script else 'Film'} for your yes: {f['title']} [{code}]"
    note = f"Look at this first: {f['careful']}\n\n" if f["careful"] else ""
    note += f"What changed: {v['change_plan']}\n\n" if v["change_plan"] else ""
    file = None if script else _preview(v)
    body = _script(v) if script else ("The film is attached, in a smaller size.\nFor a comment on one moment, start the line with its time, like 0:12 the music is too loud."
                                      if file else "The film is too big for an email. Open it in the app on the Mac.")
    m.set_content(f"{f['title']}, version {v['number']}\n\n{HOW}\n{note}{body}\n")
    if file:
        kind = ("image", file.suffix[1:].replace("jpg", "jpeg")) if file.suffix != ".mp4" else ("video", "mp4")
        m.add_attachment(file.read_bytes(), maintype=kind[0], subtype=kind[1], filename=f"{re.sub(r'[^A-Za-z0-9]+', '_', f['title'])[:50]}{file.suffix}")
    return m


# -- reading his answer --------------------------------------------------------------------------------------
def words(m: EmailMessage) -> str:
    """Only what he typed: no quoted mail, no signature."""
    part = m.get_body(("plain", "html"))
    if part is None:
        return ""
    t = part.get_content()
    if part.get_content_type() == "text/html":
        t = re.split(r'<(?:div|blockquote)[^>]*(?:gmail_quote|type="cite")', t)[0]
        t = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"(?i)<br\s*/?>|</(?:p|div)>", "\n", t)))
    out = []
    for x in t.replace("\r", "").split("\n"):
        if x.startswith(">") or x.strip() == "--" or re.match(r"\s*(On .+(wrote:|@)|-+ ?Original Message|From: |Sent from my )", x):
            break
        out.append(x)
    return "\n".join(out).strip()


def meaning(text: str) -> tuple[str, list[dict]]:
    """yes and no count only when nothing else is written. "Yes, but ..." is a comment, never an approval."""
    t = re.sub(r"[\s.!,]+", " ", text).strip().lower()
    if not t:
        return "", []
    if t in YES:
        return "approve", []
    if t in NO:
        return "reject", []
    out = []
    for x in filter(None, (x.strip() for x in text.split("\n"))):
        if k := re.match(r"(\d{1,2}):([0-5]\d)\s*[-:,]?\s*(.+)", x):
            out.append({"t": int(k[1]) * 60 + int(k[2]), "text": k[3]})
        elif out and out[-1]["t"] is None:
            out[-1]["text"] += "\n" + x
        else:
            out.append({"t": None, "text": x})
    return "rework", out


def _reply(box, m: EmailMessage, text: str, address: str) -> None:
    r = EmailMessage()
    r["From"], r["To"], r["Message-ID"] = f"LUXE STUDIOS <{address}>", address, make_msgid(domain="luxe.local")
    # without the code: this message must never be read as an answer
    r["Subject"] = "Re: " + re.sub(r"^(re:\s*)+|\s*\[LUXE [^\]]*\]", "", str(m["Subject"]).replace("\n", " "), flags=re.I)
    r["In-Reply-To"] = r["References"] = str(m["Message-ID"])
    r.set_content(text + "\n")
    box.send(r)


def tick(db: DB, box=None, address: str = "", now: float | None = None) -> None:
    now = now or time.time()
    if box is None:
        if now - _last[0] < EVERY or not (s := settings()):
            return
        _last[0], address = now, s["address"]
        box = Gmail(address, s["password"])
    with db.tx() as c:
        for q in SCHEMA.split(";"):
            c.execute(q)
    _read(db, box, address, now)
    for f in core.waiting(db):
        kind = f["status"].removesuffix("_wait")
        v = db.one("SELECT * FROM versions WHERE film_id=? AND kind=? ORDER BY number DESC LIMIT 1", f["id"], kind)
        if not v or f["sample"] or db.one("SELECT 1 FROM mails WHERE version_id=?", v["id"]):
            continue
        code = f"LUXE {secrets.token_hex(8)}"
        m = compose(db, f, v, code, address)
        # saved first: after a crash one mail may be missing, but he never gets the same one again and again
        with db.tx() as c:
            c.execute("INSERT INTO mails(version_id,film_id,code,message_id,sent) VALUES(?,?,?,?,?)", (v["id"], f["id"], code, str(m["Message-ID"]), now))
        try:
            box.send(m)
        except Exception:
            with db.tx() as c:
                c.execute("DELETE FROM mails WHERE version_id=?", (v["id"],))
            raise
        with db.tx() as c:
            event(c, f["id"], f"{kind} sent by email")


def _read(db: DB, box, address: str, now: float) -> None:
    # answers to older versions are still read for two weeks, so that he hears why they do not count
    open_ = {r["code"]: r for r in db.all("SELECT * FROM mails WHERE answered IS NULL AND sent>?", now - 14 * 86400)}
    if not open_:
        return
    for m in box.answers(list(open_)):
        mid, code = str(m["Message-ID"]), re.search(r"LUXE [0-9a-f]{16}", str(m["Subject"]))
        r = open_.get(code[0]) if code else None
        if not r or mid == r["message_id"] or parseaddr(str(m["From"]))[1].lower() != address.lower() or db.one("SELECT 1 FROM mails_seen WHERE message_id=?", mid):
            continue
        what, notes = meaning(words(m))
        done = False
        if not what:
            text = "Your answer was empty. Write yes, no, or your comments."
        else:
            try:
                core.decide(db, r["film_id"], r["version_id"], what, notes, words=f"by email: {words(m)}"[:2000])
                done = True
                text = {"approve": "Approved. The work goes on.", "reject": "Rejected. This one stops here.",
                        "rework": "Got your comments. The crew changes it and sends you the new version."}[what]
            except core.Refused as e:
                done, text = True, f"This answer was not used. {e}"
        with db.tx() as c:
            c.execute("INSERT INTO mails_seen VALUES(?,?)", (mid, now))
            if done:
                c.execute("UPDATE mails SET answered=? WHERE id=?", (now, r["id"]))
        if done:
            open_.pop(code[0])
        _reply(box, m, text, address)
