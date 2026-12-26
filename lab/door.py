"""Who may change the lab. Everyone who reaches its page may look; whatever changes anything needs this start's token, which a browser gets in one of three ways:
by the admin link that every start writes anew, by the way in that works once and that a start opens the browser of this machine with, or by a passphrase.
The token decides and never the address, for behind a proxy on this machine every visitor looks local. It is GSD's way (services/api/admin_link.py), and its passphrase file is taken too."""
from __future__ import annotations

import hmac
import os
import secrets
import threading
import time
from pathlib import Path

HEADER = "X-GSD-Admin"
PASSPHRASE_FILE, PASSPHRASE_ENV = ".admin-passphrase", "GSD_DASHBOARD_ADMIN_PASSPHRASE_FILE"
PASSPHRASE_LEAST = 4
WRONG_WAITS = 1.0  # seconds; one guess is judged at a time, so guesses come one a wait from everywhere together, and nobody is locked out
WAY_IN_HOLDS = 600.0


class Shut(Exception):
    """Not let in, with the words for it and the HTTP status."""

    def __init__(self, said: str, code: int = 403):
        super().__init__(said)
        self.code = code


def _same(given: str, held: str) -> bool:
    return bool(given and held) and hmac.compare_digest(given.encode("utf-8", "surrogatepass"), held.encode("utf-8", "surrogatepass"))


class Door:
    def __init__(self, folder: Path, link: Path, *, wait=time.sleep):
        """folder: where the passphrase is looked for, and in each folder above it. link: the file the admin link is written to."""
        self.token = secrets.token_urlsafe(32)
        self.folder, self.link, self.wait = folder.resolve(), link, wait
        self.once: tuple[str, float] | None = None
        self.lock, self.judging = threading.Lock(), threading.Lock()

    def write_link(self, page: str) -> None:
        """For the user of this folder alone to read. A lab that ends takes it away."""
        self.link.unlink(missing_ok=True)
        with os.fdopen(os.open(self.link, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as out:
            out.write(f"{page}/#admin={self.token}\n")

    def way_in(self) -> str:
        """Works once: it stands on the command line of a browser, where other users of the machine may read it."""
        with self.lock:
            self.once = (secrets.token_urlsafe(32), time.monotonic() + WAY_IN_HOLDS)
            return self.once[0]

    def passphrase(self) -> tuple[str, Path | None]:
        """The first line of the nearest file, four characters or more. One above the lab's own folder counts only if it is this user's. Read anew each time, so it can be changed while the lab runs."""
        named = os.environ.get(PASSPHRASE_ENV, "").strip()
        places = [Path(named)] if named else [folder / PASSPHRASE_FILE for folder in (self.folder, *self.folder.parents)]
        for at, file in enumerate(places):
            try:
                if at and hasattr(os, "getuid") and file.stat().st_uid != os.getuid():
                    continue
                first = (file.read_text(encoding="utf-8").splitlines() or [""])[0].strip()
            except (OSError, UnicodeDecodeError):
                continue
            return (first, file) if len(first) >= PASSPHRASE_LEAST else ("", file)
        return "", None

    def knows(self, given: str | None) -> bool:
        return _same(given or "", self.token)

    def enter(self, given: dict) -> dict:
        """The token, for the way in that works once or for the passphrase."""
        once = str(given.get("once") or "")
        if once:
            with self.lock:
                held, self.once = self.once, None if self.once and _same(once, self.once[0]) else self.once
            if held and _same(once, held[0]) and time.monotonic() < held[1]:
                return {"token": self.token}
            raise Shut("that way in has been used, or is of an earlier start")
        held, _file = self.passphrase()
        if not held:
            raise Shut("no passphrase is set for this lab")
        if not self.judging.acquire(blocking=False):
            raise Shut("another passphrase is being judged: try again", 429)
        try:
            if _same(str(given.get("passphrase") or "").strip(), held):
                return {"token": self.token}
            self.wait(WRONG_WAITS)
        finally:
            self.judging.release()
        raise Shut("that is not the passphrase")
