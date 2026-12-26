import sys
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lab import laws, server, store, watching  # noqa: E402

STEP = 0.5


class Clock:
    now = 1_000_000.0

    def time(self) -> float:
        return self.now


class Pretend(server.Lab):
    def __init__(self, cores: int, needs):
        self.clock = Clock()
        for module in (server, store, watching):
            module.time = self.clock
        self.folder = tempfile.TemporaryDirectory()
        self.data = Path(self.folder.name)
        self.store = store.Store(self.data / "lab.sqlite")
        (self.data / "tmp").mkdir()
        self.lock = threading.RLock()
        self.needs, self.had, self.slots = needs, {}, []
        self.wanted = self.cores = self.threads = cores
        self.workers = {number: {"process": None, "pipe": SimpleNamespace(send=lambda _job: None), "ready": True, "run": None, "goes": None} for number in range(1, cores + 1)}
        self.gone = {}
        self.stopping, self.watches, self.films, self.seen, self.done_lately = {}, {}, {}, {}, []
        self.pace, self.others, self.moving = (0.0, {}), (None, 0.0, []), self.clock.now
        self.kept = (0.0, {})
        self.paused = self.leaving = self.closing = False
        self.racing = self.race_wanted = None
        self.study = SimpleNamespace(takes=lambda: 0, asked={"on": False}, note={})
        self.engines = [{"id": "auto", "label": "auto", "available": True}]
        self.identity, self.processor = {"build": 0, "lab": 0}, "none"
        for at, law in enumerate(laws.BUILT_IN):
            self.store.do("INSERT INTO laws (id, at, law) VALUES (?, ?, ?)", law["id"], at, server.json.dumps(law))

    def want(self, seeds: int, n: int = 64, law: str = "d3", turns: int = 0) -> list[int]:
        before = {row["id"] for row in self.store.ask("SELECT id FROM runs")}
        self.ask_for({"laws": [law], "sizes": [n], "seeds": seeds, "first_seed": len(before)})
        made = [row["id"] for row in self.store.ask("SELECT id FROM runs ORDER BY place, id") if row["id"] not in before]
        for run in made:
            self.store.do("UPDATE runs SET turns=? WHERE id=?", turns, run)
        return made

    def go(self, seconds: float) -> None:
        until = self.clock.now + seconds
        while self.clock.now < until:
            self._hand_out()
            self.clock.now += STEP
            for number, one in self.workers.items():
                run = one["run"]
                if run is None:
                    continue
                if not self.slots or not any(slot["run"] == run and slot["to"] is None for slot in self.slots):
                    self.slots.append({"run": run, "number": number, "from": self.clock.now - STEP, "to": None})
                self.had[run] = self.had.get(run, 0.0) + STEP
                done = self.had[run] >= self.needs(one["job"])
                if done or run in self.stopping:
                    next(slot for slot in self.slots if slot["run"] == run and slot["to"] is None)["to"] = self.clock.now
                    self._heard(*(("done", number, (run, {"wall": self.had[run], "curve": []}, [(0, 1)])) if done else ("stopped", number, (run, None, None))))

    def close(self) -> None:
        self.store.db.close()
        self.folder.cleanup()


def ends(said: str, wrong: int) -> None:
    print(f"\n{wrong} wrong" if wrong else f"\n{said}")
    sys.exit(bool(wrong))
