"""The grid of the Run page and the random starts.  uv run python tools/check_seeds.py
Does a number set in the grid give so many seeds, no more and no fewer, whichever way it was changed, and is nothing that has begun or ended lost unasked? Does every seed from random
draw its own number of links, the same one each time? (made-up runs on a made-up clock)"""
import statistics
import tempfile
from pathlib import Path

from pretend import Pretend, ends

from lab import laws, server, store, worker

HOURS = 3600 * 50
D4 = laws.at_size(next(law for law in laws.BUILT_IN if law["id"] == "d4n"), 256)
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

    def set(self, n: int, start: str, seeds: int, law: str = "d4n", **more) -> dict:
        return self.seeds({"law": law, "n": n, "start": start, "seeds": seeds, **more})

    def there(self, n: int, start: str, law: str = "d4n") -> list[int]:
        return [row["seed"] for row in self.store.ask("SELECT seed FROM runs WHERE law=? AND n=? AND start=? AND status IN ('done', 'queued', 'running', 'paused') ORDER BY seed", law, n, start)]

    def cell(self, n: int, start: str, law: str = "d4n") -> dict:
        return next((one for one in self.state()["line"] if (one["law"], one["n"], one["start"]) == (law, n, start)), {})


def refused(ask, given) -> bool:
    try:
        ask(given)
    except (ValueError, KeyError):
        return True
    return False


# 1. what a random start draws
for law in laws.BUILT_IN:
    drawn = [laws.start_degree(law, n, seed) for n in laws.RUNGS for seed in range(1000)]
    parts = [sum(at / 10 < one / (2 * law["k"]) <= (at + 1) / 10 for one in drawn) for at in range(10)]
    check(f"{law['name']}: 4,000 seeds from random begin with {min(drawn):g} to {max(drawn):g} links a node, {statistics.mean(drawn):.2f} on average, and every tenth of the way holds {min(parts)} to {max(parts)} of them",
          0 < min(drawn) and max(drawn) <= 2 * law["k"] and abs(statistics.mean(drawn) - law["k"]) < 0.12 * law["k"] / 2 and min(parts) > 320 and max(parts) < 480)
check("a seed draws the same each time, and another at another size", all(laws.start_degree(D4, 256, seed) == laws.start_degree(D4, 256, seed) for seed in range(50)) and sum(laws.start_degree(D4, 256, seed) != laws.start_degree(D4, 64, seed) for seed in range(50)) >= 45)
check("no graph is asked for with more links than its nodes have pairs, or than a run may have", all(laws.start_degree({"k": k}, n, seed) <= min(30, n - 1) for k in (4, 6, 40, None) for n in (8, 64) for seed in range(300)))

# 2. the numbers
lab = Kept(2, lambda job: 20 if job["n"] == 64 else HOURS)
check("50 asked for from empty are seeds 0 to 49", lab.set(1024, "empty", 50)["asked"] == 50 and lab.there(1024, "empty") == list(range(50)))
check("1,000 instead are 950 more", lab.set(1024, "empty", 1000) == {"seeds": 1000, "asked": 950, "dropped": 0, "ended": 0} and lab.there(1024, "empty") == list(range(1000)))
check("and 100 instead of 1,000 lets go of the 900 highest", lab.set(1024, "empty", 100)["dropped"] == 900 and lab.there(1024, "empty") == list(range(100)))
check("the same number again changes nothing", lab.set(1024, "empty", 100) == {"seeds": 100, "asked": 0, "dropped": 0, "ended": 0})
check("up again they are the same seeds as before", lab.set(1024, "empty", 120)["asked"] == 20 and lab.there(1024, "empty") == list(range(120)))
check("the other start, and the other sizes, are left alone", lab.there(1024, "random") == [] and lab.there(256, "empty") == [])
lab.set(4096, "random", 20), lab.set(256, "random", 20), lab.set(64, "random", 20), lab.set(64, "empty", 20)
asked = lab.store.ask("SELECT n, seed, start, degree FROM runs")
check("each run from random is asked for with the links its seed draws, and none from empty with any", all(row["degree"] == (laws.start_degree(D4, row["n"], row["seed"]) if row["start"] == "random" else None) for row in asked))

lab.go(60)
first = [job for job in lab.store.ask("SELECT n, start FROM runs WHERE status='done' OR status='running'")]
check(f"whichever was asked for first, the smallest graphs go first: {sorted({row['n'] for row in first})}", {row["n"] for row in first} == {64} and len({row["start"] for row in first}) >= 1)
lab.go(60 * 2)
over = lab.set(64, "random", 0)
check(f"what has ended stays, whatever the number: {over}", over["ended"] == over["seeds"] == lab.cell(64, "random")["done"] > 0 and lab.cell(64, "random")["queued"] == 0)

# 3. runs that have begun
lab.go(60 * 7)
begun = [row["seed"] for row in lab.store.ask("SELECT seed FROM runs WHERE n=256 AND start='random' AND (goes IS NOT NULL OR status='running') ORDER BY seed")]
fewer = lab.set(256, "random", len(begun))
check(f"of 20 seeds {len(begun)} have begun: down to {len(begun)} lets go of the others, without a question", 0 < len(begun) < 20 and fewer["dropped"] == 20 - len(begun) and lab.there(256, "random") == begun)
asks = lab.set(256, "random", 0)
check(f"down to none asks first, and says what would be lost: {asks}", asks["would_drop"] == asks["begun"] == len(begun) and asks["seconds"] > 0 and asks["dropped"] == 0 and lab.there(256, "random") == begun)
check("only a plain yes will do", all("would_drop" in lab.set(256, "random", 0, sure=yes) for yes in (1, "true", None)))
sure = lab.set(256, "random", 0, sure=True)
lab.stop({"what": "pause"})
lab.go(5)
lab.stop({"what": "go"})
lab.go(120)
check("after it they are gone, and stay gone when everything is stopped and resumed", sure["dropped"] == len(begun) and lab.there(256, "random") == [])
check("asked for once more they begin anew", lab.set(256, "random", 3)["asked"] == 3 and lab.there(256, "random") == [0, 1, 2] and lab.store.ask("SELECT COUNT(*) AS many FROM runs WHERE n=256 AND start='random' AND status='queued' AND goes IS NULL")[0]["many"] == 3)

# 4. everything stopped and resumed
lab.stop({"what": "pause"})
lab.go(5)
held = {row["id"]: lab.had.get(row["id"]) for row in lab.store.ask("SELECT id FROM runs WHERE status='queued'")}
check("Stop all: nothing runs, and nothing is lost", not lab.state()["running"] and lab.state()["paused"] and lab.there(256, "random") == [0, 1, 2])
raised = lab.set(256, "empty", 5)["asked"]
lab.go(60)
check("seeds asked for meanwhile wait too", raised == 5 and not lab.state()["running"])
lab.line({"do": "pause", "cells": [["d4n", 4096]]})
lab.stop({"what": "go"})
lab.line({"do": "go", "all": True})
lab.go(60)
check("Resume all: all of it goes on, also what was paused by itself before", len(lab.state()["running"]) == 2 and lab.cell(4096, "random")["paused"] == 0 and all(lab.had.get(run) is None or lab.had[run] >= (had or 0) for run, had in held.items()))

# 5. other engines, and what is refused
lab.store.do("UPDATE runs SET engine='numba' WHERE n=1024 AND seed<30")
own = [one for one in lab.state()["line"] if one["n"] == 1024 and one["own"]]
check("runs made with one engine by hand are told apart and not counted", sum(one["queued"] + one["running"] + one["paused"] + one["done"] for one in own) == 90)
check("a law, a start, a size or a number that is none is refused", all(refused(lab.seeds, {"law": "d4n", "n": 64, "start": "empty", "seeds": 5, **given}) for given in ({"law": "x"}, {"law": "d4"}, {"start": "both"}, {"start": "x"}, {"n": 3}, {"n": 10 ** 6}, {"seeds": -1}, {"seeds": 10 ** 6})))

lab.close()

# 6. both starts on the Compare page
lab = Kept(2, lambda _job: HOURS)
lab.ask_for({"laws": ["d3"], "sizes": [256], "seeds": 6, "start": "both"})
lab.go(60 * 40)
together, alone = (next(cell for cell in lab.summary("auto", start)["cells"] if cell["law"] == "d3") for start in ("both", "random"))
check(f"both starts stand in one cell, each with its own count: {together['asked']} = {' + '.join(str(one['asked']) for one in together['by_start'])}", together["asked"] == 12 and [(one["start"], one["asked"]) for one in together["by_start"]] == [("empty", 6), ("random", 6)] and alone["asked"] == 6)
check("and every seed says what it began with", sorted((point["start"], point["degree"] is not None) for point in together["points"]) == [("empty", False)] * len([p for p in together["points"] if p["start"] == "empty"]) + [("random", True)] * len([p for p in together["points"] if p["start"] == "random"]) and len(together["points"]) > 0)
lab.close()

# 7. a new folder, and one of the build before
class Fresh(server.Lab):
    def look_after(self) -> None:
        pass


with tempfile.TemporaryDirectory() as folder:
    lab = Fresh(Path(folder))
    held = {(row["law"], row["n"], row["start"]): row["count"] for row in lab.store.ask("SELECT law, n, start, COUNT(*) AS count FROM runs GROUP BY law, n, start")}
    check("a new folder begins with 50 seeds from empty and 50 from random at each size, of degree 4", held == {("d4n", n, start): 50 for n in laws.RUNGS for start in ("empty", "random")})
    at_first = lab.store.ask("SELECT n, start FROM runs ORDER BY first DESC, near DESC, turns, place, batch DESC, id LIMIT 20")
    check("the smallest first, from both", {row["n"] for row in at_first} == {64} and sum(row["start"] == "random" for row in at_first) == 10)
    lab.store.do("UPDATE runs SET status='done' WHERE start='random' AND n=64")
    db = lab.store.db
    for index in ("runs_as_they_go", "runs_by_start"):
        db.execute(f"DROP INDEX {index}")
    db.execute("ALTER TABLE runs DROP COLUMN degree")
    db.execute("CREATE INDEX runs_in_line ON runs (status, first DESC, near DESC, turns, batch DESC, place, id)")
    db.commit()
    db.close()
    after = store.Store(Path(folder) / "lab.sqlite")
    check("random starts of the build before keep the links they had", {(row["start"], row["degree"]) for row in after.ask("SELECT DISTINCT start, degree FROM runs")} == {("empty", None), ("random", laws.DEGREE_BEFORE)})
    check("and its line is put in the new order", {row["name"] for row in after.ask("SELECT name FROM sqlite_master WHERE type='index' AND name LIKE 'runs%'")} >= {"runs_as_they_go", "runs_by_start"} and not after.ask("SELECT name FROM sqlite_master WHERE name='runs_in_line'"))
    after.db.close()

ends("The grid gives the seeds it is set to, and every random start draws its own links.", wrong)
