"""Everything about looking at single runs: putting one ahead of all others, seeing it live, and the films."""
from __future__ import annotations

import json
import time
from time import perf_counter

from . import film, line, worker
from .store import unpacked

WATCHED_FOR = 6.0  # seconds after the page last asked to see a run live
LOOKS = ("looks", "share", "pieces", "words")
SLOT = 60.0
SLOTS_AT_THE_LOWEST = 3
PACE_HOLDS = 10.0
ASKED_AGAIN_AFTER = 10
CELL = ("law", "n", "engine", "start")


class Watching:
    """The part of the server that Lab takes in."""

    # ---- one run ahead of all others

    def first(self, given: dict) -> dict:
        """Puts a run at the head of the queue, or back in it. It gets a core at once, takes no turns and gives way to nobody; the run that made room is saved."""
        run, on = int(given["id"]), bool(given.get("on", True))
        with self.lock:
            found = self.store.ask("SELECT status FROM runs WHERE id=?", run)
            if not found or found[0]["status"] not in ("queued", "running", "paused"):
                raise ValueError("that run is not waiting or running")
            at = time.time() if on else 0.0
            self.store.do("UPDATE runs SET first=?, status=CASE WHEN ? AND status='paused' THEN 'queued' ELSE status END WHERE id=?", at, on, run)
            if on and self.stopping.get(run) == "paused":
                self.stopping[run] = "queued"
            self.others = (None, 0.0, [])
            for one in self.workers.values():
                if one["run"] == run:
                    one["job"]["first"], one["began"] = at, time.time()
        return {"id": run, "first": on}

    def grow(self, given: dict) -> dict:
        """The next seed of a cell, first in line: the first of those that still wait to begin, else one that nobody asked for yet. Or the one named."""
        law, n = self.law(str(given["law"])), int(given["n"])
        start, engine = str(given.get("start") or "empty"), str(given.get("engine") or "auto")
        if given.get("seed") in (None, ""):
            seen = []
            for begin in self._starts(start):  # of both together, the one of which fewer have begun
                [last] = self.store.ask("SELECT MAX(seed) AS seed, COALESCE(SUM(status='done' OR goes IS NOT NULL OR turns>0 OR first>0 OR status='running'), 0) AS begun, MIN(CASE WHEN status IN ('queued', 'paused') AND goes IS NULL AND turns=0 AND first=0 THEN seed END) AS waits FROM runs "
                                        "WHERE law=? AND n=? AND start=? AND engine=? AND status<>'cancelled'", law["id"], n, begin, engine)
                seen.append((last["begun"], begin, last["waits"] if last["waits"] is not None else 0 if last["seed"] is None else last["seed"] + 1))
            _begun, start, seed = min(seen, key=lambda one: one[0])
        else:
            seed = int(given["seed"])
        paused = self.paused
        self.ask_for({"laws": [law["id"]], "sizes": [n], "first_seed": seed, "seeds": 1, "start": start, "engine": engine, "until": "floor"})
        self.paused = paused
        [row] = self.store.ask("SELECT id, status FROM runs WHERE law=? AND n=? AND seed=? AND start=? AND engine=? AND status NOT IN ('failed', 'cancelled') ORDER BY id DESC LIMIT 1", law["id"], n, seed, start, engine)
        if row["status"] in ("queued", "running", "paused"):
            self.first({"id": row["id"]})
        return {"id": row["id"], "seed": seed}

    @staticmethod
    def _there(one: dict) -> bool:
        """Does the run of this worker stand at the lowest energy of its law, as far as it told?"""
        above = (one["goes"] or {}).get("above")
        return above is not None and above <= 1e-9

    def _slot(self, one: dict) -> float | None:
        return None if one["job"]["first"] else SLOT * (SLOTS_AT_THE_LOWEST if self._there(one) else 1)

    def _make_room(self, count: int) -> None:
        """Saves as many running runs as those that go first need, the ones longest in their slot before others, and those at the lowest energy last."""
        busy = [one for one in self.workers.values() if one["run"] is not None]
        idle = sum(one["ready"] and one["run"] is None for one in self.workers.values())
        coming = sum(one["run"] in self.stopping for one in busy)
        others = [one for one in busy if one["run"] not in self.stopping and not one["job"]["first"]]
        others.sort(key=lambda one: (self._there(one), one["began"]))
        for one in others[:max(0, count - idle - coming)]:
            self._stop_run(one["run"], "queued")

    # ---- how a run goes

    @staticmethod
    def _merge(one: dict, found: dict) -> None:
        """A worker tells two things: at the end of a stretch how the run goes, and every few seconds what its graph looks like."""
        held = one["goes"] or {}
        if "curve" in found:
            one["goes"] = {**{key: held[key] for key in LOOKS if key in held}, **found}
        elif held:
            floor, curve = held.get("floor_a_node"), held["curve"]
            degree = round(2 * found.pop("links") / one["job"]["n"], 3)
            if found["sweeps"] > 1.03 * curve[-1][0]:
                curve = [*curve, [found["sweeps"], round(found["energy_a_node"], 5), degree]]
            one["goes"] = {**held, **found, "mean_degree": degree, "above": None if floor is None else round(found["energy_a_node"] - floor, 6), "curve": curve}

    # ---- live

    def watch_file(self, run: int):
        return self.data / "tmp" / f"{run}.watch"

    def now_file(self, run: int):
        return self.data / "tmp" / f"{run}.now"

    def _forget_the_watched(self) -> None:
        for run, last in list(self.watches.items()):
            if time.time() - last > WATCHED_FOR:
                del self.watches[run]
                self.watch_file(run).unlink(missing_ok=True)
                self.now_file(run).unlink(missing_ok=True)

    def live(self, run: int) -> dict:
        """A run as it is this moment. Asking is what makes its worker show it."""
        found = self.store.ask("SELECT id, n, status, first, near, turns, batch, place, (SELECT made FROM batches WHERE batches.id=runs.batch) AS made FROM runs WHERE id=?", run)
        if not found:
            raise ValueError("no such run")
        [row] = found
        with self.lock:
            one = next((one for one in self.workers.values() if one["run"] == run), None)
            goes = one["goes"] if one else None
            if row["status"] == "running":
                self.watch_file(run).touch()
                self.watches[run] = time.time()
        ahead, slot = self._line(row) if row["status"] == "queued" else (None, None)
        return {"id": run, "status": row["status"], "first": row["first"] > 0, "turns": row["turns"], "goes": goes, "now": film.read_now(self.now_file(run)) if row["status"] == "running" else None,
                "ahead": ahead, "slot": slot, "paused": self.paused, "held": self._held_by(), "busy": sum(one["run"] is not None for one in self.workers.values())}

    def _held_by(self) -> str | None:
        return "race" if self.racing is not None or self.race_wanted is not None else "study" if self._own_cores() == 0 else None

    def _others(self, row: dict) -> list[dict]:
        place = tuple(row[key] for key in ("first", "near", "batch", "place", "id"))
        held, until, others = self.others
        if held == place and perf_counter() < until:
            return others
        begun = perf_counter()
        sooner = "(first>?1 OR first=?1 AND near>?2)"
        before = "(place<?4 OR place=?4 AND (batch>?3 OR batch=?3 AND id<?5))"
        others = self.store.ask(f"SELECT {', '.join(CELL)}, status, turns, first>0 AS put, {sooner} AS sooner, first=?1 AND near=?2 AS level, {before} AS before, COUNT(*) AS count FROM runs "
                                f"WHERE status IN ('queued', 'running') AND id<>?5 GROUP BY {', '.join(CELL)}, status, turns, put, sooner, level, before", *place)
        self.others = (place, perf_counter() + ASKED_AGAIN_AFTER * (perf_counter() - begun), others)
        return others

    def _line(self, row: dict) -> tuple[int, dict | None]:
        ahead, slots, seconds, pace, others = 0, 0.0, 0.0, self._pace(), self._others(row)
        for other in others:
            waits = other["status"] == "queued"
            at_most = int(waits) if other["sooner"] else max(0, row["turns"] - other["turns"] - (not waits) + other["before"]) if other["level"] else 0
            ahead += other["count"] if waits and at_most else 0
            if at_most and not other["put"]:
                each, ending = pace.get(tuple(other[key] for key in CELL), (SLOT, 0.0))
                taken = line.slots_taken(other["count"], at_most, ending)
                slots, seconds = slots + taken, seconds + taken * each
        if row["first"] or self.paused or self._held_by():
            return ahead, None
        free = self._cores_free_in(pace, sum(other["count"] for other in others if other["put"]))
        left = line.seconds_until_free(free, slots, seconds / slots if slots else SLOT)
        kept = worker.state_file(self.data, row["id"])
        since = max(self.moving, kept.stat().st_mtime if kept.is_file() else row["made"] or 0.0)
        return ahead, None if left is None else {"left": round(left, 1), "waited": round(max(0.0, time.time() - since), 1)}

    def _cores_free_in(self, pace: dict, kept: int) -> list[float]:
        with self.lock:
            busy = [one for one in self.workers.values() if one["run"] is not None and not one["job"]["first"]]
            left = [0.0 if one["run"] in self.stopping else max(0.0, min(self._slot(one) - (time.time() - one["began"]), pace.get(tuple(one["job"][key] for key in CELL), (SLOT, 0.0))[0])) for one in busy]
        cores = max(0, self._own_cores() - kept)
        return sorted([*left, *[0.0] * (cores - len(left))])[:cores]

    def _pace(self) -> dict:
        at, held = self.pace
        if time.time() - at > PACE_HOLDS:
            held = {}
            for cell in self.store.ask(f"SELECT {', '.join(CELL)}, SUM(turns) AS turns, SUM(status='done') AS done, SUM(CASE WHEN status='done' THEN MIN(ended-began, ?) ELSE 0 END) AS last FROM runs GROUP BY {', '.join(CELL)}", SLOT):
                slots = cell["turns"] + cell["done"]
                if slots:
                    held[tuple(cell[key] for key in CELL)] = ((cell["turns"] * SLOT + cell["last"]) / slots, cell["done"] / slots)
            self.pace = (time.time(), held)
        return held

    def forecast(self, law: str, n: int, engine: str, start: str) -> dict:
        """What became of the ended seeds of a cell that once looked as others look now: for each look of a graph that was not at its end, how often it led to which end, every frame of their films counted once."""
        ends, looks, filmed = {}, {}, 0
        for row in self.store.ask("SELECT id, json_extract(result, '$.end') AS end, json_extract(result, '$.reached') AS reached FROM runs WHERE status='done' AND law=? AND n=? AND engine=? AND start IN (SELECT value FROM json_each(?))", law, n, engine, json.dumps(self._starts(start))):
            if not row["reached"]:
                continue
            ends[row["end"]] = ends.get(row["end"], 0) + 1
            seen = self.seen.get(row["id"])
            if seen is None:
                _n, frames = film.split(film.read_raw(worker.film_file(self.data, row["id"])))
                if not frames:
                    continue
                seen = {}
                for _sweeps, frame in frames:
                    name, share = film.told_of(frame)
                    if name and share < 1.0:
                        seen[name] = seen.get(name, 0) + 1
                self.seen[row["id"]] = seen
            filmed += 1
            for name, count in seen.items():
                held = looks.setdefault(name, {})
                held[row["end"]] = held.get(row["end"], 0) + count
        return {"ends": ends, "looks": looks, "filmed": filmed}

    # ---- films

    def film(self, run: int, after: int) -> tuple[bytes, dict]:
        """(bytes, facts): the frames of a run's film from number `after` on, with the last graph it was saved with at its end."""
        found = self.store.ask("SELECT id, law, n, status, result, goes, edges FROM runs WHERE id=?", run)
        if not found:
            raise ValueError("no such run")
        [row] = found
        own = worker.film_file(self.data, run)
        stamp = ((own.stat().st_mtime_ns, own.stat().st_size) if own.is_file() else None, row["status"], row["goes"] and hash(row["goes"]))
        with self.lock:
            held = self.films.get(run)
        if held is None or held[0] != stamp:
            frames = [frame for _sweeps, frame in film.split(film.read_raw(own))[1]]
            told = json.loads(row["result"] or row["goes"] or "{}")
            stands = row["edges"] is not None and (row["status"] in ("done", "queued", "paused") or not frames)
            if stands and (row["status"] == "done" or not frames or film.sweeps_of(frames[-1]) < told.get("sweeps", 0) * (1 - 1e-9)):
                frames = film.ended_in(frames, row["n"], unpacked(row["edges"]), told, self.law(row["law"]))
            held = (stamp, frames)
            with self.lock:
                self.films[run] = held
                while len(self.films) > 120:
                    del self.films[next(iter(self.films))]
        frames = held[1]
        return film.HEAD.pack(film.MARK, row["n"], 2) + b"".join(frames[max(0, after):]), {"Frames": len(frames), "Status": row["status"]}
