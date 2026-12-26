"""The laws of the grid, and what their runs are made of.  uv run python tools/check_laws.py
Does a new folder hold degree 4 alone, and an older one what was run in it? Is every change of a law another law? Does a deleted law take all of its own along, and nothing else, also while it runs?
And are the pieces of a graph measured right, on tori and Klein bottles built by hand? (made-up runs on a made-up clock)"""
import json
import tempfile
from pathlib import Path

from pretend import Pretend, ends

from lab import laws, pieces, server, worker
from lab.store import packed

HOURS = 3600 * 50
EXAMPLES = {law["name"]: law for law in laws.EXAMPLES}
wrong = 0


def check(said: str, fine: bool) -> None:
    global wrong
    wrong += not fine
    print(f"{'ok   ' if fine else 'WRONG'} {said}")


def refused(ask, given) -> bool:
    try:
        ask(given)
    except (ValueError, KeyError):
        return True
    return False


# 1. pieces, by hand
def sheet(across: int, along: int, *, mirrored: bool = False, turn: int = 0, first: int = 0) -> list[tuple[int, int]]:
    """A grid of so many nodes across and along, closed both ways: along with a turn, or mirrored, which makes it a Klein bottle."""
    def at(x, y):
        if y == along:
            x, y = (-x if mirrored else x + turn), 0
        return first + (x % across) + across * y
    return [pair for y in range(along) for x in range(across) for pair in ((at(x, y), at(x + 1, y)), (at(x, y), at(x, y + 1)))]


for across, along, given, wanted in (
        (8, 8, {}, ("torus", 64, 8, 8.0, False)), (5, 30, {}, ("torus", 150, 5, 30.0, True)), (30, 5, {}, ("torus", 150, 5, 30.0, True)), (8, 32, {}, ("torus", 256, 8, 32.0, False)), (7, 37, {}, ("torus", 259, 7, 37.0, True)),
        (16, 5, {"turn": 3}, ("torus", 80, 8, 10.0, False)),  # one step along and three back is a way round of eight
        (12, 5, {"mirrored": True}, ("Klein bottle", 60, 10, 6.0, False)),  # five steps along come back mirrored, and only ten as they went
        (26, 5, {"mirrored": True}, ("Klein bottle", 130, 10, 13.0, False)), (6, 40, {"mirrored": True}, ("Klein bottle", 240, 6, 40.0, True)), (52, 5, {"mirrored": True}, ("Klein bottle", 260, 10, 26.0, False))):
    edges = sheet(across, along, **given)
    [one] = pieces.of(across * along, edges)
    check(f"{across} across, {along} along{', mirrored' if given.get('mirrored') else ', turned by 3' if given else ''}: {pieces.words([one])}{', thin' if one['thin'] else ''}", (one["is"], one["nodes"], one["round"], one["long"], one["thin"]) == wanted)
two = pieces.of(214, sheet(8, 8) + sheet(5, 30, first=64))
check(f"two pieces, the largest first, and as thin as that one: {pieces.words(two)}", [one["nodes"] for one in two] == [150, 64] and pieces.is_thin({"made_of": two}) and not pieces.is_thin({"made_of": two[::-1]}))
check("a graph with a hole is made of no closed sheets", pieces.of(64, sheet(8, 8)[1:]) is None and not pieces.is_thin({"made_of": None}) and not pieces.is_thin({}))


# 2. the laws of a folder
class Folder(server.Lab):
    def look_after(self) -> None:
        pass


def names(lab) -> list[str]:
    return [law["id"] for law in lab.state()["laws"]]


with tempfile.TemporaryDirectory() as folder:
    lab = Folder(Path(folder))
    check(f"a new folder holds degree 4 alone, and offers the others to start from: {', '.join(one['name'] for one in lab.state()['examples'])}", names(lab) == ["d4n"] and len(lab.state()["examples"]) == 3)
    first, six = laws.whole(laws.FIRST), laws.whole(EXAMPLES["Degree 6"])
    kept = lab.keep_law({"spec": six, "name": "Degree 6"})
    check("degree 6 can be added back, below it, under GSD's own hash", kept["new"] and names(lab) == ["d4n", kept["id"]] and lab.state()["laws"][1]["card"]["law"] == laws.whole_name(EXAMPLES["Degree 6"]))
    check("adding the same law again adds none", not lab.keep_law({"spec": six})["new"] and len(names(lab)) == 2)
    changed, marks = [], {one["card"]["law"] for one in lab.state()["laws"]}
    for touch in (lambda s: s["terms"][0]["coeff"].update(c0=5.5), lambda s: s["dynamics"].update(beta=3.96), lambda s: s["dynamics"]["beta_scale"].update(r=0.56), lambda s: s["terms"][0]["params"].update(k=5), lambda s: s["dynamics"]["move_mix"].update({"add": 0.4, "delete": 0.4, "swap": 0.2})):
        spec = json.loads(json.dumps(first))
        touch(spec)
        changed.append(lab.keep_law({"spec": spec}))
        marks.add(lab.state()["laws"][-1]["card"]["law"])
    check(f"{len(changed)} small changes make {len(changed)} other laws, each with its own hash and no seeds", all(one["new"] for one in changed) and len(marks) == 7 and not lab.store.ask("SELECT id FROM runs WHERE law<>'d4n'"))
    lab.drop_law({"id": changed[0]["id"], "sure": True})
    lab.keep_law({"spec": laws.whole(EXAMPLES["Degree 3"])})
    check("a law added after another was deleted stands last", names(lab)[-1] == "x" + laws.whole_name(EXAMPLES["Degree 3"])[:8] and changed[0]["id"] not in names(lab))
    lab.store.db.close()

with tempfile.TemporaryDirectory() as folder:  # as builds 10 to 16 kept them
    lab = Folder(Path(folder))
    for at, law in enumerate(laws.BUILT_IN):
        lab.store.do("INSERT OR REPLACE INTO laws (id, at, law) VALUES (?, ?, ?)", law["id"], at, json.dumps(law))
    lab.ask_for({"laws": ["d3", "d5"], "sizes": [64], "seeds": 3})
    lab.line({"do": "stop", "law": "d5"})
    ended = {row["seed"]: row["id"] for row in lab.store.ask("SELECT id, seed FROM runs WHERE law='d4n' AND n=64 AND start='empty' AND seed<3")}
    for seed, edges, closed in ((0, sheet(8, 8), True), (1, sheet(5, 12) + [(60, 61)], False), (2, sheet(12, 5, mirrored=True), True)):
        lab.store.do("UPDATE runs SET status='done', edges=?, result=? WHERE id=?", packed(edges), json.dumps({"sheet": {"closed": closed}, "end": "x"}), ended[seed])
    lab.store.do("UPDATE runs SET n=60 WHERE id=?", ended[2])
    states = Path(folder) / worker.STATES
    states.mkdir(exist_ok=True)
    fresh = lab.store.ask("SELECT MAX(id) AS last FROM runs")[0]["last"]
    waits = lab.store.ask("SELECT id FROM runs WHERE law='d3' ORDER BY id LIMIT 1")[0]["id"]
    lab.store.do("UPDATE runs SET goes='{}' WHERE id=?", waits)
    for run in (fresh + 1, ended[0], waits):
        worker.state_file(Path(folder), run).touch()
    lab.store.db.close()
    lab = Folder(Path(folder))
    check("an older folder keeps a law that was run, which can now be deleted, and lets go of those that were not", names(lab) == ["d4n", "d3"] and lab.state()["laws"][1]["own"] is True)
    check("what a deleted run had left behind is gone, so that no new run goes on from it; what waits keeps its own", not worker.state_file(Path(folder), fresh + 1).exists() and not worker.state_file(Path(folder), ended[0]).exists() and worker.state_file(Path(folder), waits).exists())
    made = {seed: json.loads(lab.store.ask("SELECT result FROM runs WHERE id=?", run)[0]["result"])["made_of"] for seed, run in ended.items()}
    check(f"runs that ended before are measured from their last graphs: {pieces.words(made[0])}; {pieces.words(made[2])}", made[0][0]["round"] == 8 and made[1] is None and made[2][0]["round"] == 10)
    lab.store.db.close()


# 3. deleting
class Kept(Pretend):
    """A run that is set aside leaves its state and tells how it went, as a worker does."""

    def _heard(self, kind: str, number: int, found) -> None:
        if kind == "stopped":
            worker.state_file(self.data, found[0]).parent.mkdir(parents=True, exist_ok=True)
            worker.state_file(self.data, found[0]).touch()
            found = (found[0], {"cpu": self.had[found[0]], "above": 0.5, "sweeps": 1}, [(0, 1)])
        super()._heard(kind, number, found)

    def go(self, seconds: float) -> None:
        super().go(seconds)
        self._clear_away()

    def files(self, runs) -> int:
        return sum(file(self.data, run).exists() for run in runs for file in (worker.state_file, worker.film_file))


lab = Kept(4, lambda _job: HOURS)
(lab.data / worker.FILMS).mkdir()
for law in ("d3", "d6", "d4n"):
    lab.want(5, law=law)
lab.go(60 * 9)
of = {law: [row["id"] for row in lab.store.ask("SELECT id FROM runs WHERE law=?", law)] for law in ("d3", "d6", "d4n")}
for runs in of.values():
    for run in runs:
        worker.film_file(lab.data, run).touch()
running = {one["law"] for one in lab.state()["running"]}
asks = lab.drop_law({"id": "d6"})
check(f"a law is deleted after a question, which says what goes: {asks}", asks["runs"] == 5 and asks["seconds"] > 0 and not asks["deleted"] and len(lab.store.ask("SELECT id FROM runs WHERE law='d6'")) == 5)
check("and only a plain yes is one", all(not lab.drop_law({"id": "d6", "sure": yes})["deleted"] for yes in (1, "yes", None)))
others = lab.files(of["d3"])
lab.drop_law({"id": "d6", "sure": True})
check(f"it is off the page at once, though some of it still ran ({', '.join(sorted(running))} did)", "d6" not in names(lab) and "d6" not in {one["law"] for one in lab.state()["running"]} and "d6" in running)
check("nor can it be asked for while it goes", refused(lab.ask_for, {"laws": ["d6"], "sizes": [64], "seeds": 1}))
lab.go(5)
check("a moment later its runs, their films and what was saved of them are gone", not lab.store.ask("SELECT id FROM runs WHERE law='d6'") and lab.files(of["d6"]) == 0 and not lab.store.ask("SELECT id FROM laws WHERE id='d6'") and lab.store.get("gone") == {})
check("the other laws keep theirs, and go on", len(lab.store.ask("SELECT id FROM runs WHERE law='d3'")) == 5 and lab.files(of["d3"]) >= others and lab.state()["running"])
last = max(run for runs in of.values() for run in runs)
gone = lab.drop_law({"id": "d4n", "sure": True})
lab.go(5)
check("degree 4 stays, and only its runs go", gone["stays"] and "d4n" in names(lab) and not lab.store.ask("SELECT id FROM runs WHERE law='d4n'"))
lab.seeds({"law": "d4n", "n": 64, "start": "empty", "seeds": 2})
check("new runs have new numbers, never those of deleted ones", min(row["id"] for row in lab.store.ask("SELECT id FROM runs WHERE law='d4n'")) > last)
check("a law that is not there cannot be deleted", refused(lab.drop_law, {"id": "d6"}) and refused(lab.drop_law, {"id": "d4"}) and refused(lab.drop_law, {}))
moved = lab.line({"do": "pause", "law": "d3"})["runs"]
lab.go(60 * 3)
check(f"one law is stopped by itself, all {moved} of it, and the other goes on", moved == 5 and {one["law"] for one in lab.state()["running"]} == {"d4n"})
check("and resumed", lab.line({"do": "go", "law": "d3"})["runs"] == 5)
lab.close()

with tempfile.TemporaryDirectory() as folder:  # closed while a deleted law was still being saved
    lab = Folder(Path(folder))
    kept = lab.keep_law({"spec": laws.whole(EXAMPLES["Degree 5"])})
    lab.ask_for({"laws": [kept["id"]], "sizes": [64], "seeds": 2})
    lab.store.put("gone", {kept["id"]: lab.store.ask("SELECT MAX(id) AS last FROM runs")[0]["last"]})
    lab.store.db.close()
    lab = Folder(Path(folder))
    check("a deletion that a closing lab cut short is finished at the next start", names(lab) == ["d4n"] and not lab.store.ask("SELECT id FROM runs WHERE law<>'d4n'") and len(lab.store.ask("SELECT id FROM runs")) == 400)
    lab.store.db.close()

ends("Degree 4 comes first, every other law is added, changed and deleted by itself, and pieces are measured right.", wrong)
