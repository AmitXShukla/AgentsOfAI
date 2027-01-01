"""Copies the newest mails from your mailbox into a folder. It only reads. Your mails stay as they are.

python fetch_mail.py --server imap.gmail.com --user you@gmail.com
"""
import argparse
import getpass
import imaplib
import re
from pathlib import Path


def unread(box):
    return len(box.search(None, "UNSEEN")[1][0].split())


def copy_mails(box, folder, count=30):
    """The mailbox is opened read-only, so the server itself refuses every change."""
    answer, _ = box.select("INBOX", readonly=True)
    if answer != "OK":
        raise SystemExit("I can't open the inbox.")
    before = unread(box)
    Path(folder).mkdir(exist_ok=True)
    saved = 0
    for number in box.search(None, "ALL")[1][0].split()[-count:]:
        parts = box.fetch(number, "(UID BODY.PEEK[])")[1]           # PEEK: look, and don't mark it as read
        found = next((part for part in parts if isinstance(part, tuple)), None)
        if not found:
            continue
        text = found[0] + b"".join(part for part in parts if isinstance(part, bytes))
        uid = re.search(rb"UID (\d+)", text)
        file = Path(folder) / f"mail-{int(uid[1] if uid else number):08d}.eml"
        if not file.exists():
            file.write_bytes(found[1])
            saved += 1
    return saved, before, unread(box)


if __name__ == "__main__":
    words = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    words.add_argument("--server", required=True, help="for example imap.gmail.com")
    words.add_argument("--user", required=True, help="your mail address")
    words.add_argument("--folder", default="my_inbox")
    words.add_argument("--count", type=int, default=30)
    chosen = words.parse_args()

    password = getpass.getpass("App password (you don't see it while you type): ")      # never write it in a file
    with imaplib.IMAP4_SSL(chosen.server, timeout=60) as box:
        try:
            box.login(chosen.user, password.replace(" ", "") if "gmail" in chosen.server else password)
        except imaplib.IMAP4.error as error:
            raise SystemExit(f"The server says no: {error}") from None
        saved, before, after = copy_mails(box, chosen.folder, chosen.count)
    print(f"{saved} new copies in {chosen.folder}\nUnread mails in your mailbox: {before} before, {after} after")
