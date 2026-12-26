"""Can a visitor change anything, or learn what lets one in? And is what many ask for made once? Everything here goes over HTTP, as from a browser or from who would like to be one. (made-up runs on a made-up clock)"""
import gzip
import http.client
import json
import os
import re
import socket
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path

from pretend import Pretend, ends

from lab import door as doors
from lab import server, shared

wrong = 0


def check(said: str, fine: bool) -> None:
    global wrong
    wrong += not fine
    print(f"{'ok   ' if fine else 'WRONG'} {said}")


lab = Pretend(2, lambda _job: 3600 * 50)
runs = lab.want(6, law="d4n")
lab.go(30)
lab.store.do("UPDATE runs SET status='failed', error=? WHERE id=?", "ValueError: no\n\nTraceback in /home/someone/lab/worker.py", runs[-1])
lab.study.told_now, lab.study.set, lab.study.forget = lambda: {"state": {}}, lambda _asked: {}, lambda: {}
home = tempfile.TemporaryDirectory()
folder = Path(home.name) / "above" / "lab"
folder.mkdir(parents=True)
door = doors.Door(folder, folder / "admin-link", wait=lambda seconds: time.sleep(0.3))
door.write_link("http://127.0.0.1:1")
A = server.Answers
A.lab, A.door, A.shared, A.hosts, A.base = lab, door, shared.Shared(), {"127.0.0.1", "example.org"}, ""
web = ThreadingHTTPServer(("127.0.0.1", 0), A)
web.daemon_threads = True
threading.Thread(target=web.serve_forever, daemon=True).start()
PORT = web.server_address[1]


def ask(path: str, body=None, token: str | None = None, method: str | None = None, **headers):
    line = http.client.HTTPConnection("127.0.0.1", PORT, timeout=10)
    sent = {"Host": "example.org", **{name.replace("_", "-"): value for name, value in headers.items()}, **({doors.HEADER: token} if token is not None else {})}
    if body is not None:
        body = json.dumps(body)
        sent.setdefault("Content-Type", "application/json")
    line.request(method or ("GET" if body is None else "POST"), path, body, sent)
    found = line.getresponse()
    read = found.read()
    line.close()
    return found.status, read, found


def as_it_was() -> str:
    return json.dumps([lab.store.ask("SELECT * FROM runs ORDER BY id"), lab.store.ask("SELECT * FROM laws ORDER BY id"), lab.store.ask("SELECT * FROM kept"), lab.wanted, lab.paused], default=str)


# ---- nothing changes without the token
source = Path(server.__file__).read_text(encoding="utf-8")
changes = sorted(set(re.findall(r'"(/api/[a-z/]+)": (?:lab|lambda)', source)))
before = as_it_was()
tries = [("no token", {}), ("an empty one", {"token": ""}), ("a wrong one", {"token": "x" * 43}), ("nearly the right one", {"token": door.token[:-1]}), ("the right one in the address", {}), ("the word of a proxy that it is local", {"X_Forwarded_For": "127.0.0.1", "X_Real_IP": "127.0.0.1", "Host": "127.0.0.1"})]
answers = {what: {ask(path + (f"?token={door.token}" if "address" in what else ""), {"do": "stop", "all": True, "what": "all", "id": runs[0], "batch": 1, "count": 1, "laws": ["d3"], "sizes": [64], "law": "d4n", "n": 64}, **how)[0] for path in changes} for what, how in tries}
check(f"{len(changes)} ways to change the lab, tried with {', '.join(answers)}: all refused, and nothing has changed", len(changes) >= 15 and all(codes == {403} for codes in answers.values()) and as_it_was() == before)
check("what only who runs it may read is refused too", {ask(path)[0] for path in ("/api/failed", "/api/line?cells=d4n:64")} == {403} and ask("/api/failed", token=door.token)[0] == 200)
code, _body, _found = ask("/api/line", {"do": "pause", "cells": [["d4n", 64]]}, token=door.token)
check("with the token it is done", code == 200 and as_it_was() != before)
check("the page is told who it is", json.loads(ask("/api/access")[1])["admin"] is False and json.loads(ask("/api/access", token=door.token)[1])["admin"] is True)

# ---- what a visitor can read gives nothing away
public = ["/", "/api/state", "/api/summary", "/api/curves?law=d4n&n=64", "/api/forecast?law=d4n&n=64", f"/api/run?id={runs[-1]}", f"/api/live?id={runs[0]}", f"/api/film?id={runs[0]}", "/api/study", "/api/race?law=d4n", "/api/export.csv", "/api/access", "/door.js", "/card/law_badge.js"]
read = {path: ask(path) for path in public}
check("everything there is to see is open to a visitor", all(code == 200 for code, _body, _found in read.values()))
check("and holds neither the token, nor a file's place on this machine", not any(door.token.encode() in body or b"/home/" in body or b"Traceback" in body for _code, body, _found in read.values()))
outside = ["/../lab/server.py", "/..%2flab/server.py", "/%2e%2e/data/admin-link", "/card/../../data/admin-link", "//etc/passwd", "/../data/admin-link"]
check("no file outside web/ is given", all(ask(path)[0] == 404 for path in outside))
check("nobody can put the page in a frame, or run a script of their own in it", all(name in read["/"][2].headers for name in ("Content-Security-Policy", "X-Frame-Options", "X-Content-Type-Options")) and "unsafe-inline' 'self'" not in read["/"][2].headers["Content-Security-Policy"] and "script-src" not in read["/"][2].headers["Content-Security-Policy"])
check("another name than the lab's is not answered", ask("/", Host="evil.example")[0] == 403)

# ---- one request is never taken for two
for said, raw in {"a body in pieces": b"POST /api/enter HTTP/1.1\r\nHost: example.org\r\nTransfer-Encoding: chunked\r\n\r\n0\r\n\r\nGET /api/access HTTP/1.1\r\nHost: example.org\r\n\r\n", "a look that brings a body": b"GET /api/access HTTP/1.1\r\nHost: example.org\r\nContent-Length: 40\r\n\r\nGET /api/access HTTP/1.1\r\nHost: evil\r\n\r\n",
                  "a change without the token": b"POST /api/line HTTP/1.1\r\nHost: example.org\r\nContent-Length: 60\r\n\r\nGET /api/access HTTP/1.1\r\nHost: example.org\r\nX-Pad: 12345678\r\n\r\n"}.items():
    with socket.create_connection(("127.0.0.1", PORT), timeout=5) as line:
        line.sendall(raw)
        got = b""
        try:
            while piece := line.recv(65536):
                got += piece
        except ConnectionResetError:
            pass
    check(f"{said} gets one answer, and the line is closed", got.count(b"HTTP/1.1 ") == 1 and got.startswith((b"HTTP/1.1 400", b"HTTP/1.1 403")))

# ---- the ways in
link = door.link.read_text().strip()
check("the admin link is for this user's eyes alone, and holds the token", door.link.stat().st_mode & 0o777 == 0o600 and link == f"http://127.0.0.1:1/#admin={door.token}")
once = door.way_in()
first, second = ask("/api/enter", {"once": once}), ask("/api/enter", {"once": once})
check("the way in that a browser is opened with works once", first[0] == 200 and json.loads(first[1])["token"] == door.token and second[0] == 403)
os.environ.pop(doors.PASSPHRASE_ENV, None)
check("without a passphrase none is taken", ask("/api/enter", {"passphrase": ""})[0] == 403 and ask("/api/enter", {"passphrase": "None"})[0] == 403 and not json.loads(ask("/api/access")[1])["passphrase"])
above = folder.parent / doors.PASSPHRASE_FILE
above.write_text("abc\n")
check("one of three characters is none", ask("/api/enter", {"passphrase": "abc"})[0] == 403)
above.write_text("correct horse\nnot this line\n")
good = ask("/api/enter", {"passphrase": "correct horse "})
check("the one in a folder above the lab's lets in, as on GSD's page", good[0] == 200 and json.loads(good[1])["token"] == door.token and json.loads(ask("/api/access")[1])["passphrase"])
begun = time.monotonic()
codes: list[int] = []
guesses = [threading.Thread(target=lambda at=at: codes.append(ask("/api/enter", {"passphrase": f"guess {at}"})[0])) for at in range(30)]
for one in guesses:
    one.start()
for one in guesses:
    one.join()
check(f"thirty guesses at once: {codes.count(403)} judged in {time.monotonic() - begun:.1f} s, the others sent away", set(codes) == {403, 429} and codes.count(403) <= 3)
check("and who has the passphrase gets in right after", ask("/api/enter", {"passphrase": "correct horse"})[0] == 200)
check("a long or a strange body is no way in", ask("/api/enter", {"passphrase": "x" * 9000})[0] == 413 and ask("/api/enter", ["correct horse"])[0] == 400 and ask("/api/enter", {"passphrase": ["correct horse"]})[0] == 403)
own_uid = os.getuid
os.getuid = lambda: own_uid() + 1
check("a file above that belongs to another user does not count", not door.passphrase()[0])
os.getuid = own_uid

# ---- made once for all
made = []
real = lab.summary


def slowly(engine: str, start: str) -> dict:
    made.append(1)
    time.sleep(0.4)
    return real(engine, start)


lab.summary = slowly
A.shared = shared.Shared()
crowd = [threading.Thread(target=ask, args=("/api/summary",)) for _one in range(40)]
for one in crowd:
    one.start()
for one in crowd:
    one.join()
ask("/api/summary")
check(f"forty visitors who ask for the table at once have it made {len(made)} time", len(made) == 1)
ask("/api/line", {"do": "go", "cells": [["d4n", 64]]}, token=door.token)
ask("/api/summary")
check("after a change it is made anew at once", len(made) == 2)
code, body, found = ask("/api/state", Accept_Encoding="gzip")
check(f"it is sent pressed together: {len(body):,} of {len(gzip.decompress(body)):,} bytes", found.headers["Content-Encoding"] == "gzip" and len(body) < 0.5 * len(gzip.decompress(body)) and json.loads(gzip.decompress(body))["laws"])
code, body, found = ask("/style.css")
check("and what a browser has already is not sent again", ask("/style.css", If_None_Match=found.headers["ETag"])[:2] == (304, b""))
held = len(A.shared.held)
strange = [ask(path)[0] for path in ("/api/summary?engine=zzz", "/api/summary?start=zzz", "/api/curves?law=zzz&n=64", "/api/run?id=99999", "/api/film?id=99999", "/api/curves?law=d4n&n=x")]
check(f"what is not there is not made, nor kept: {strange}", set(strange) == {400} and len(A.shared.held) == held)
small = shared.Shared(room=10_000)
for at in range(50):
    small.get(("x", at), 60, lambda at=at: (os.urandom(900), "x"))
check(f"the room is never overfilled: {small.size:,} of {small.room:,} bytes", 0 < small.size <= small.room and small.size == sum(one.size for one in small.held.values()))

# ---- under a path of the site, and by its name
A.base = "/research"
check("where a proxy passes the path on too, the lab takes it away", ask("/research/")[0] == ask("/research")[0] == ask("/research/api/state")[0] == ask("/api/state")[0] == 200 and ask("/researchers/")[0] == 404)
A.base = ""
pages = Path(server.__file__).resolve().parents[1] / "web"
absolute = [f"{file.name}: {found}" for file in (*pages.glob("*.js"), pages / "index.html") for found in re.findall(r'(?:fetch\(|href="|src=")[`"]?/[a-z]\S*', file.read_text(encoding="utf-8"))]
check(f"no address on the page leaves the path it stands under: {absolute}", not absolute)
check("a site may be named by its name or its whole address", {server.host_of(one) for one in ("snekpas.nl", "SNEKPAS.nl", "https://snekpas.nl/research", "snekpas.nl:443", "https://snekpas.nl:8443/")} == {"snekpas.nl"} and server.host_of("[::1]") == "::1")

web.shutdown()
lab.close()
home.cleanup()
ends("Visitors look, and only who holds the token changes anything.", wrong)
