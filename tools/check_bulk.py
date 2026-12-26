"""Can runs be paused, let go on and stopped in bulk, by law and size, and does a stop hold whatever comes after it? And does a new folder begin with degree 4 alone? (made-up runs on a made-up clock)"""
import tempfile
from pathlib import Path

from pretend import STEP, Pretend, ends

from lab import laws, server, worker

HOURS = 3600 * 50
wrong = 0


def check(said: str, fine: bool) -> None:
    global wrong
    wrong += not fine
    print(f"{'ok   ' if fine else 'WRONG'} {said}")


class Kept(Pretend):
    """A run that is set aside leaves its state and tells how it went, as a worker does."""

    def _heard(self, kind: str, number: int, found) -> None:
        if kind == "stopped":
            worker.state_file(self.data, found[0]).parent.mkdir(parents=True, exist_ok=True)
            worker.state_file(self.data, found[0]).touch()
            found = (found[0], {"cpu": self.had[found[0]], "above": 0.5, "sweeps": 1}, [(0, 1)])
        super()._heard(kind, number, found)

    def cell(self, law: str, n: int) -> dict:
        return next((one for one in self.state()["line"] if (one["law"], one["n"]) == (law, n)), {})

    def running(self) -> list[tuple]:
        return [(one["law"], one["n"]) for one in self.state()["running"]]


def refused(ask, given) -> bool:
    try:
        ask(given)
    except ValueError:
        return True
    return False


D6 = [["d6", 64], ["d6", 256]]
lab = Kept(4, lambda _job: HOURS)
for law in ("d3", "d6"):
    for n in (64, 256):
        lab.want(5, n=n, law=law)
lab.go(60 * 6)
begun = [row["id"] for row in lab.store.ask("SELECT id FROM runs WHERE law='d6' AND (goes IS NOT NULL OR status='running')")]
cost = lab.look_at_line({"cells": "d6:64,d6:256"})
check(f"before a stop the page can say what it costs: {cost}", cost["runs"] == 10 and cost["begun"] == len(begun) > 0 and abs(cost["seconds"] - sum(lab.had[run] for run in begun)) <= len(begun) * STEP)

moved = lab.line({"do": "pause", "cells": D6})["runs"]
check(f"all {moved} runs of a law are paused at once, those under way too, and the page is told so before they are saved", moved == 10 and lab.cell("d6", 64)["paused"] == 5 and lab.cell("d6", 256)["paused"] == 5 and lab.cell("d6", 64)["running"] == 0)
before = dict(lab.had)
lab.go(60 * 20)
still = {run: had for run, had in lab.had.items() if run in begun}
check("none of them gets a slot any more, while those of the other law go on", all(had - before.get(run, 0) <= 2 * STEP for run, had in still.items()) and set(lab.running()) <= {("d3", 64), ("d3", 256)} and len(lab.running()) == 4)
check("they are still on the Compare page and in the CSV", sum(cell["paused"] for cell in lab.summary("auto", "empty")["cells"] if cell["law"] == "d6") == 10 and lab._kept()["begun"] >= len(begun))
check("asking for them again starts none twice, and says that they are paused", lab.ask_for({"laws": ["d6"], "sizes": [64], "seeds": 1, "first_seed": lab.store.ask("SELECT MIN(seed) AS seed FROM runs WHERE law='d6' AND n=64")[0]["seed"]}) == {"batch": None, "asked": 0, "there_already": 1, "paused": 1})

moved = lab.line({"do": "go", "cells": [["d6", 64]]})["runs"]
lab.go(60 * 15)
check(f"{moved} of one size are let go on, from where they were, and the other size stays paused", moved == 5 and lab.cell("d6", 256)["paused"] == 5 and lab.cell("d6", 64)["paused"] == 0 and any(lab.had[run] > had + 50 for run, had in still.items()) and lab.store.ask("SELECT COUNT(*) AS many FROM runs WHERE law='d6' AND n=64 AND had>0")[0]["many"] > 0)

[one] = [row["id"] for row in lab.store.ask("SELECT id FROM runs WHERE law='d6' AND n=256 ORDER BY id LIMIT 1")]
lab.first({"id": one})
lab.go(10)
check("a paused run that is put first runs at once", lab.state()["running"][0]["id"] == one and lab.cell("d6", 256)["paused"] == 4)

ended = lab.store.ask("SELECT id FROM runs WHERE law='d6' AND n=64 ORDER BY id LIMIT 1")[0]["id"]
lab.line({"do": "pause", "run": ended})
lab.go(5)
lab.store.do("UPDATE runs SET status='done', result=? WHERE id=?", server.json.dumps({"cpu_run": 1.0, "cpu_probes": 0.0, "end": "x"}), ended)
moved = lab.line({"do": "stop", "cells": D6})["runs"]
check(f"{moved} are stopped at once: waiting, paused, under way and put first alike", moved == 9 and all(lab.cell("d6", n)[state] == 0 for n in (64, 256) for state in ("queued", "running", "paused")))
lab.stop({"what": "pause"})
lab.stop({"what": "go"})
lab.go(60 * 10)
left = {row["status"]: row["count"] for row in lab.store.ask("SELECT status, COUNT(*) AS count FROM runs WHERE law='d6' GROUP BY status")}
check(f"a pause of the whole queue right after it brings none of them back, and what had ended stays: {left}", left == {"cancelled": 9, "done": 1} and set(lab.running()) <= {("d3", 64), ("d3", 256)})
check("stopping them again finds nothing to stop", lab.line({"do": "stop", "cells": D6})["runs"] == 0)

lab.line({"do": "pause", "cells": [["d3", 64]]})
lab.line({"do": "go", "cells": [["d3", 64]]})
lab.go(60 * 3)
check("a pause taken back before the runs are saved leaves none behind", lab.cell("d3", 64)["paused"] == 0)
batch = lab.store.ask("SELECT MIN(batch) AS batch FROM runs WHERE law='d3'")[0]["batch"]
check("a whole batch can be paused and let go on too", lab.line({"do": "pause", "batch": batch})["runs"] == 5 and lab.line({"do": "go", "batch": batch})["runs"] == 5)
check("what names no runs, or nothing to do, is refused", all(refused(lab.line, given) for given in ({"do": "stop"}, {"do": "stop", "cells": []}, {"do": "burn", "all": True}, {"do": "stop", "all": 0})))
lab.close()

lab = Kept(2, lambda _job: HOURS)
runs = lab.want(3, law="d6")
lab.go(20)
lab.line({"do": "stop", "cells": [["d6", 64]]})
lab.leaving = True
for one in lab.workers.values():
    lab._stop_run(one["run"], "queued")
    one["process"] = type("Gone", (), {"is_alive": lambda self: False, "exitcode": 1})()
lab._keep_the_workers()
check("nor does closing the lab while they are still being saved", lab.store.ask("SELECT DISTINCT status FROM runs") == [{"status": "cancelled"}])
lab.close()


class Fresh(server.Lab):
    def look_after(self) -> None:
        pass


with tempfile.TemporaryDirectory() as folder:
    lab = Fresh(Path(folder))
    held = {row["law"]: row["count"] for row in lab.store.ask("SELECT law, COUNT(*) AS count FROM runs GROUP BY law")}
    check(f"a new folder begins with these: {held}", held == {"d4n": 400})
    others = [lab.keep_law({"spec": laws.whole(law)})["id"] for law in laws.EXAMPLES]
    check(f"and the others, {', '.join(others)}, can be asked for once they are added", lab.ask_for({"laws": others, "sizes": [64], "seeds": 3})["asked"] == 9)
    lab.store.db.close()

for host, port, wanted in (("127.0.0.1", 8770, "http://127.0.0.1:8770"), ("0.0.0.0", 8800, "http://127.0.0.1:8800"), ("192.168.1.5", 8770, "http://192.168.1.5:8770")):
    check(f"listening on {host}, port {port}, the page is opened at {wanted}", server.address(host, port) == wanted)

ends("Runs are paused, let go on and stopped in bulk, and a stop holds.", wrong)
