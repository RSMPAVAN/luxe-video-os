"""Asks for the Gmail address and its app password, tests both, and keeps them in .env on this Mac only."""
import getpass
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import imaplib
import smtplib

ENV = Path(__file__).resolve().parents[1] / ".env"
print("\nLUXE: approve by email\n\nYou need a Google app password, not your normal password.\nMake one here: https://myaccount.google.com/apppasswords (name it LUXE)\n")
address = input("Your Gmail address: ").strip()
password = getpass.getpass("The 16-letter app password (it stays invisible while you type): ").replace(" ", "")
try:
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as s:
        s.login(address, password)
    with imaplib.IMAP4_SSL("imap.gmail.com", timeout=30) as i:
        i.login(address, password)
except Exception as e:  # noqa: BLE001
    sys.exit(f"\nIt did not work: {e}\nNothing was saved. Check the address and the app password, then open this again.")
keep = [x for x in (ENV.read_text().splitlines() if ENV.exists() else []) if not x.startswith("LUXE_EMAIL")]
fd = os.open(ENV, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
with os.fdopen(fd, "w") as f:
    f.write("\n".join([*keep, f"LUXE_EMAIL={address}", f"LUXE_EMAIL_PASSWORD={password}"]) + "\n")
os.chmod(ENV, 0o600)
print("\nConnected. Everything that waits for you now also comes by email. You can close this window.")
