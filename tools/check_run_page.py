"""Is what the Run page is told of its runs right: those put first on top for as long as they run, the time each has had in all its slots, and the sum over every run? (made-up runs on a made-up clock)"""
from pretend import STEP, Pretend, ends

from lab import server, store, worker

HOURS = 3600 * 50
wrong = 0


def check(said: str, fine: bool) -> None:
    global wrong
    wrong += not fine
    print(f"{'ok   ' if fine else 'WRONG'} {said}")


class Timed(Pretend):
    """A run that is set aside leaves its state and its processor time, as a worker does; half of the time here, as where two workers share a core."""

    def _heard(self, kind: str, number: int, found) -> None:
        if kind == "stopped":
            worker.state_file(self.data, found[0]).parent.mkdir(parents=True, exist_ok=True)
            worker.state_file(self.data, found[0]).touch()
            found = (found[0], {"cpu": self.had[found[0]] / 2, "above": 0.5, "sweeps": 1}, [(0, 1)])
        super()._heard(kind, number, found)


lab = Timed(2, lambda _job: HOURS)
lab.want(5)
apart, told, later = 0.0, 0, 0
for _minute in range(60):
    lab.go(47)
    for one in lab.state()["running"]:
        apart, told, later = max(apart, abs(one.get("total", -HOURS) - lab.had.get(one["id"], 0.0))), told + 1, later + (one.get("total", 0) > one["elapsed"] + 60)
check(f"the time told of a run is that of all its slots: {told} times asked, {later} of them in a later slot, at most {apart:g} s off", told > 100 and later > 80 and apart <= 2 * STEP)
lab.close()

lab = Timed(1, lambda _job: HOURS)
[alone] = lab.want(1)
lab.go(60 * 7 + 20)
[one] = lab.state()["running"]
check(f"also of one that goes straight into its next slot: {one.get('total')} s in all, {one['elapsed']:g} s in this one", abs(one.get("total", 0) - 440) <= 2 * STEP and one["elapsed"] <= 25)
lab.close()

lab = Timed(4, lambda _job: HOURS)
runs = lab.want(9)
lab.go(30)
lab.first({"id": runs[6]})
lab.go(30)
lab.first({"id": runs[2]})
lab.go(30)
seen = []
for _minute in range(20):
    lab.go(55)
    seen.append([one["id"] for one in lab.state()["running"]])
check(f"two runs put first stand on top at every look for 18 minutes, the last of them highest, while {len({run for ids in seen for run in ids[2:]})} others take turns under them", all(ids[:2] == [runs[2], runs[6]] for ids in seen) and len({run for ids in seen for run in ids[2:]}) == 7)
lab.first({"id": runs[2], "on": False})
lab.go(5)
check("one that is let take turns again leaves the top", lab.state()["running"][0]["id"] == runs[6] and lab.state()["running"][1]["first"] == 0)
lab.close()

lab = Timed(1, lambda _job: 90)
lab.want(3)
lab.go(60)


def kept_now() -> dict:
    lab.kept = (0.0, {})
    return lab.state().get("kept", {})


kept = kept_now()
check(f"before any run is saved or has ended there is nothing to save as CSV: {kept}", kept == {"ended": 0, "begun": 0, "seconds": 0})
lab.go(20)
kept = kept_now()
check(f"one that was saved counts, with its time: {kept}", kept.get("ended") == 0 and kept.get("begun") == 1 and abs(kept.get("seconds", 0) - 30) <= 4 * STEP)
result = {"cpu_run": 90.0, "cpu_probes": 1.5}
lab.store.do("UPDATE runs SET status='done', goes=NULL, engine='c', start='random', result=? WHERE id=(SELECT MIN(id) FROM runs WHERE goes IS NOT NULL)", server.json.dumps(result))
kept = kept_now()
check(f"and so does one that ended, whatever its engine and start: {kept}", kept.get("ended") == 1 and kept.get("begun") == 0 and kept.get("seconds") == 91.5)
lab.close()

before = Pretend(1, lambda _job: HOURS)
[old] = before.want(1)
before.store.do("UPDATE runs SET goes=? WHERE id=?", server.json.dumps({"cpu": 75.0}), old)
before.store.do("ALTER TABLE runs DROP COLUMN had")
before.store.db.close()
again = store.Store(before.data / "lab.sqlite")
check("a folder of an earlier build is taken over, with the time its runs have had", again.ask("SELECT had FROM runs WHERE id=?", old) == [{"had": 75.0}])
again.db.close()
before.folder.cleanup()

ends("The runs put first stay on top, and every time told is the whole time.", wrong)
