"""The lab's server: hands runs to the workers, keeps what they give back, and answers the page. Standard library only."""
from __future__ import annotations

import csv
import functools
import io
import json
import multiprocessing as mp
import os
import queue
import shutil
import signal
import statistics
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from time import perf_counter
from urllib.parse import parse_qs, urlsplit

from . import BUILD, DATA, GSD, NAME, ROOT, bench, laws, leaning, pieces, worker
from . import runner as run_path
from .door import HEADER as DOOR_HEADER, Door, Shut
from .shared import Answer, Shared
from .study import Study
from .pieces import is_thin
from .store import OPEN, Store, unpacked
from .watching import Watching

SEEDS_AT_MOST, RUNS_AT_MOST = 10_000, 200_000
SEEDS_A_ROUND = 10
SEEDS_AT_FIRST = 50  # from the empty graph and as many from a random one, at every size, asked for by itself in a new folder
TOGETHER, BOTH = "both", ("empty", "random")
OWN_ENGINE = "auto"  # the grid counts the runs made with it
KEPT_HOLDS = 5.0  # seconds that the sum over all runs stands before it is made again
NOT_THERE = {"above the floor", "closed ladders", "ladders and cubes"}


def processor() -> str:
    try:
        lines = Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines()
        return next((line.split(":", 1)[1].strip() for line in lines if line.startswith("model name")), "unknown processor")
    except OSError:
        return "unknown processor"


def cores() -> tuple[int, int]:
    threads = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count() or 1
    try:
        found = {(Path(f"/sys/devices/system/cpu/cpu{at}/topology/physical_package_id").read_text(), Path(f"/sys/devices/system/cpu/cpu{at}/topology/core_id").read_text()) for at in os.sched_getaffinity(0)}
        return len(found) or threads, threads
    except (OSError, AttributeError):
        return threads, threads


class Lab(Watching):
    def __init__(self, data: Path, workers: int | None = None, go: bool = False):
        self.data, self.store = data, Store(data / "lab.sqlite")
        (data / "tmp").mkdir(parents=True, exist_ok=True)
        (data / worker.FILMS).mkdir(parents=True, exist_ok=True)
        for left in (data / "tmp").iterdir():
            left.unlink(missing_ok=True)
        self.context = mp.get_context("spawn")
        self.told = self.context.Queue()
        self.cores, self.threads = cores()
        self.processor = processor()
        self.lock = threading.RLock()
        self.workers: dict[int, dict] = {}
        self.numbers = 0
        self.wanted = int(workers or self.store.get("workers") or max(1, self.cores))
        self.paused = not go and bool(self.store.ask("SELECT id FROM runs WHERE status='queued' LIMIT 1"))  # left from an earlier session: they wait for a press
        self.racing: dict | None = None
        self.race_wanted: dict | None = None
        self.stopping: dict[int, str] = {}
        self.done_lately: list[tuple[float, float]] = []
        self.closing = self.leaving = False
        self.watches: dict[int, float] = {}
        self.films: dict = {}
        self.seen: dict[int, dict] = {}
        self.pace: tuple[float, dict] = (0.0, {})
        self.others: tuple = (None, 0.0, [])
        self.kept: tuple[float, dict] = (0.0, {})
        self.moving = time.time()
        self.gone: dict[str, int] = self.store.get("gone") or {}  # laws that were deleted while they still ran, each with the last run that goes with it
        self._settle_the_laws()
        self._clear_away()
        self._clear_what_was_left()
        self._measure_what_ended()
        marks = ", ".join("?" for _law in laws.RETIRED)
        self.store.do(f"UPDATE runs SET status='cancelled' WHERE status='queued' AND law IN ({marks})", *laws.RETIRED)  # what still waits of a law that has gone waits no longer; what has ended stays, and is in the CSV
        self.engines = run_path.engines_here()
        self.identity = {"build": int((GSD / "BUILD_NUMBER").read_text().strip()), "lab": BUILD, "began": round(time.time(), 3)}
        if self.store.get("begun") is None and not self.store.ask("SELECT id FROM batches LIMIT 1"):  # a new folder: nothing in it, and degree 4 to compute
            self.ask_for({"laws": [law["id"] for law in (laws.FIRST,)], "sizes": laws.RUNGS, "first_seed": 0, "seeds": SEEDS_AT_FIRST, "start": TOGETHER})
            self.store.put("begun", time.time())
            self.store.put("by_size", time.time())
        elif self.store.get("by_size") is None:  # a folder from before build 5: the new law joins the queue, which waits for a press as always
            waits = self.paused
            self.ask_for({"laws": [law["id"] for law in (laws.FIRST,)], "sizes": laws.RUNGS, "first_seed": 0, "seeds": SEEDS_AT_FIRST, "start": TOGETHER})
            self.paused = waits or not go
            self.store.put("by_size", time.time())
        if self.store.get("begun") is None:
            self.store.put("begun", time.time())
        self.study = Study(self.store, self.context, data, self.cores)
        self.thread = threading.Thread(target=self.look_after, daemon=True)
        self.thread.start()

    # ---- the laws

    def _settle_the_laws(self) -> None:
        """Degree 4 is the first, always. Until build 17 the examples stood on the page by themselves: one that was run stays, as a law that was added, and one that was not goes."""
        self.store.do("INSERT INTO laws (id, at, law) VALUES (?, 0, ?) ON CONFLICT(id) DO UPDATE SET at=0, law=excluded.law", laws.FIRST["id"], json.dumps(laws.FIRST))
        for place, law in enumerate(laws.EXAMPLES, 1):
            if self.store.ask("SELECT id FROM runs WHERE law=? AND status<>'cancelled' LIMIT 1", law["id"]):
                self.store.do("UPDATE laws SET at=?, law=? WHERE id=?", place, json.dumps({**law, "own": True}), law["id"])
            else:
                self.store.do("DELETE FROM laws WHERE id=?", law["id"])

    def laws(self, every: bool = False) -> list[dict]:
        """Those of the page; every: also those that have gone, but were run."""
        hidden = {*laws.RETIRED, *self.gone} - {laws.FIRST["id"]}
        return [json.loads(row["law"]) for row in self.store.ask("SELECT id, law FROM laws ORDER BY at, id") if every or row["id"] not in hidden]

    @staticmethod
    @functools.lru_cache(maxsize=512)
    def _said(law: str) -> str:
        law = json.loads(law)
        return json.dumps({"formula": laws.formula(law), "fingerprint": laws.fingerprint(law)[:8], "squares_a_link": laws.squares_a_link(law), "floor": laws.floor(law), "card": {"law": laws.whole_name(law), "spec": laws.whole(law)}, **Lab.by_size(law)})

    @staticmethod
    def by_size(law: dict) -> dict:
        """The beta at each size where it follows N, and the beta at which a sheet of that size melts, for a law with the degree 4 law's energy."""
        follows = laws.follows(laws.whole(law)["dynamics"])
        return {**({"betas": {str(n): float(f"{laws.at_size(law, n)['beta']:.4g}") for n in laws.RUNGS}} if follows else {}), **({"melts": {str(n): round(laws.melting(n), 2) for n in laws.RUNGS}} if laws.makes_sheets(law) else {})}

    def told_of(self, law: dict) -> dict:
        return {**{key: value for key, value in law.items() if key != "spec"}, **json.loads(self._said(json.dumps(law, sort_keys=True)))}

    def law(self, name: str) -> dict:
        found = next((law for law in self.laws(every=True) if law["id"] == name), None)
        if found is None:
            raise ValueError(f"no law is named {name}")
        return found

    def look_at_law(self, given: dict) -> dict:
        """What the Custom tab says of the law on its card before it is kept: its name, or why it is none."""
        try:
            law = laws.custom(given.get("spec"))
        except (TypeError, KeyError, ValueError) as wrong:
            return {"problems": [part for part in str(wrong).split("; ") if part]}
        mark = laws.whole_name(law)
        return {"problems": [], "law": mark, "here": next((one["id"] for one in self.laws() if laws.fingerprint(one) == mark), None), "floor": laws.floor(law), "floors": {str(n): laws.floor(law, n) for n in laws.RUNGS}, "betas": {str(n): laws.at_size(law, n)["beta"] for n in laws.RUNGS},
                "frozen": laws.is_frozen(law), "melts": {str(n): round(laws.melting(n), 2) for n in laws.RUNGS} if laws.makes_sheets(law) else None}

    def keep_law(self, given: dict) -> dict:
        """The law on the Custom tab's card, kept under GSD's own hash of it. One that is here already is that one."""
        law = laws.custom(given.get("spec"))
        mark = laws.whole_name(law)
        found = next((one for one in self.laws() if laws.fingerprint(one) == mark), None)
        if found is not None:
            return {"id": found["id"], "name": found["name"], "new": False}
        if "x" + mark[:8] in self.gone:
            raise ValueError("that law is still being deleted: try again in a moment")
        law.update(id="x" + mark[:8], name=str(given.get("name") or "").strip()[:40] or laws.in_four(mark), aims="your own law", about="Written on the Custom Hamiltonian tab.", own=True, made=time.time())
        self.store.do("INSERT INTO laws (id, at, law) SELECT ?, MAX(99, MAX(at)) + 1, ? FROM laws", law["id"], json.dumps(law))
        return {"id": law["id"], "name": law["name"], "new": True}

    def add_law(self, given: dict) -> dict:
        law = laws.checked(given)
        mark = laws.fingerprint(law)
        for other in self.laws():
            if laws.fingerprint(other) == mark:
                raise ValueError(f"that is {other['name']} already")
        law.update(id="x" + mark[:8], name=str(given.get("name") or f"d{law['k']} \u25a1{law['square']:g} \u03b2{law['beta']:g}")[:40], aims="your own setting", about="A setting of your own.", own=True)
        self.store.do("INSERT INTO laws (id, at, law) SELECT ?, MAX(99, MAX(at)) + 1, ? FROM laws", law["id"], json.dumps(law))
        return law

    def drop_law(self, given: dict) -> dict:
        """A law goes with all its runs, their films and what was saved of them. Degree 4 stays the first of the grid, and only its runs go. Without `sure` the answer says what would go, and nothing is done."""
        name = str(given["id"])
        if name not in {law["id"] for law in self.laws()}:
            raise ValueError("no such law here")
        with self.lock:
            [found] = self.store.ask("SELECT COUNT(*) AS runs, COALESCE(SUM(status='done'), 0) AS ended, COALESCE(SUM(CASE WHEN status='done' THEN json_extract(result, '$.cpu_run') + COALESCE(json_extract(result, '$.cpu_probes'), 0) ELSE had END), 0) AS seconds, "
                                     "COALESCE(MAX(id), 0) AS last FROM runs WHERE law=? AND status<>'cancelled'", name)
            last = found.pop("last")
            found.update(id=name, stays=name == laws.FIRST["id"], seconds=round(found["seconds"] + sum(self._time_of(one) - one["had"] for one in self.workers.values() if one["run"] is not None and one["job"]["law"] == name), 1))
            if given.get("sure") is not True:
                return {**found, "deleted": False}
            self.line({"do": "stop", "law": name})
            self.gone[name] = last
            self.store.put("gone", self.gone)
            self._clear_away()
        return {**found, "deleted": True}

    def _clear_away(self) -> None:
        """What was deleted goes once none of it runs any more: a run under way is saved first, which takes a moment."""
        for name, last in list(self.gone.items()):
            if any(one["run"] is not None and one["run"] <= last and one["job"]["law"] == name for one in self.workers.values()):
                continue
            self._drop_files(self.store.drop_runs("law=? AND id<=?", name, last))
            if name != laws.FIRST["id"]:
                self.store.do("DELETE FROM laws WHERE id=?", name)
            del self.gone[name]
            self.store.put("gone", self.gone)
            self.others, self.kept = (None, 0.0, []), (0.0, {})

    def _drop_files(self, runs: list[int]) -> None:
        for run in runs:
            worker.state_file(self.data, run).unlink(missing_ok=True)
            worker.film_file(self.data, run).unlink(missing_ok=True)

    def _clear_what_was_left(self) -> None:
        """Until build 17 a deleted run left its saved state behind, and its number was given to a new run, which would have gone on from there."""
        held = {row["id"] for row in self.store.ask("SELECT id FROM runs WHERE status IN ('queued', 'running', 'paused')")}
        for file in (self.data / worker.STATES).glob("*") if (self.data / worker.STATES).is_dir() else ():
            if file.name.split(".")[0].isdigit() and int(file.name.split(".")[0]) not in held:
                file.unlink(missing_ok=True)
        for row in self.store.ask("SELECT id FROM runs WHERE status='queued' AND goes IS NULL"):
            worker.state_file(self.data, row["id"]).unlink(missing_ok=True)

    def _measure_what_ended(self) -> None:
        """Runs that ended before build 17 were not measured piece by piece. Their last graphs are kept, so it is done here, once."""
        rows = self.store.ask("SELECT id, n, result, edges FROM runs WHERE status='done' AND edges IS NOT NULL AND json_type(result, '$.made_of') IS NULL")
        if len(rows) > 500:
            print(f"  Measuring the pieces of {len(rows):,} runs that have ended, once: a moment ...", flush=True)
        for row in rows:
            result = json.loads(row["result"])
            result["made_of"] = pieces.of(row["n"], unpacked(row["edges"])) if (result.get("sheet") or {}).get("closed") else None
            row["result"] = json.dumps(result)
        with self.store.lock:
            self.store.db.executemany("UPDATE runs SET result=? WHERE id=?", [(row["result"], row["id"]) for row in rows])
            self.store.db.commit()

    # ---- asking for runs

    def ask_for(self, given: dict) -> dict:
        names = [str(name) for name in given.get("laws") or []]
        sizes = sorted({int(n) for n in given.get("sizes") or []})
        first, count = int(given.get("first_seed") or 0), int(given.get("seeds") or 1)
        start, engine = str(given.get("start") or "empty"), str(given.get("engine") or "auto")
        limits = {int(n): int(float(value or 0)) for n, value in (given.get("sweeps") or {}).items()}
        limits = {n: run_path.in_doublings(limit) if limit > 0 else limit for n, limit in limits.items()}
        seconds, until = float(given.get("seconds") or 0), str(given.get("until") or "floor")
        held = {law["id"] for law in self.laws()}
        if not names or not set(names) <= held:
            raise ValueError("choose at least one law")
        if not sizes or any(not 8 <= n <= 32768 for n in sizes):
            raise ValueError("choose at least one size between 8 and 32,768")
        if not 1 <= count <= SEEDS_AT_MOST or first < 0:
            raise ValueError(f"choose between 1 and {SEEDS_AT_MOST:,} seeds, counted from 0 or later")
        if until not in ("floor", "gsd"):
            raise ValueError("a run ends on the floor, or by GSD's own rule")
        starts = self._starts(start)
        ready = {one["id"] for one in self.engines if one["available"] and not one.get("part_only")}
        if engine not in ready:
            raise ValueError(f"the engine {engine} does not run on this machine")
        if len(names) * len(sizes) * len(starts) * count > RUNS_AT_MOST:
            raise ValueError(f"that is more than {RUNS_AT_MOST:,} runs in one press")
        if any(limit < 0 for limit in limits.values()) or seconds < 0:
            raise ValueError("a limit is 0 (none) or more")
        rows = []
        for seed in range(first, first + count):
            for at, n in enumerate(sizes):
                for name in names:
                    for begin in starts:
                        rows.append((name, n, seed, begin, engine, limits.get(n, 0), seconds, until, (seed - first) // SEEDS_A_ROUND * 1000 + at, self._degree(name, n, seed, begin)))
        rows.sort(key=lambda row: (row[8], row[2]))
        asked = {"laws": names, "sizes": sizes, "first_seed": first, "seeds": count, "start": start, "engine": engine, "sweeps": {str(n): limits.get(n, 0) for n in sizes}, "seconds": seconds, "until": until}
        made = self.store.add_batch(asked, rows)
        self._go_on()
        return made

    @staticmethod
    def _starts(start: str) -> tuple:
        if start != TOGETHER and start not in run_path.STARTS:
            raise ValueError(f"no start is named {start}")
        return BOTH if start == TOGETHER else (start,)

    def _degree(self, law: str, n: int, seed: int, start: str) -> float | None:
        return laws.start_degree(self.law(law), n, seed) if start == "random" else None

    def seeds(self, given: dict) -> dict:
        """The grid: so many seeds of a law at a size from one start, no more and no fewer. What is missing is asked for, by the lowest seeds that are not there; what is too much is let go of, those that have not begun first and the highest seeds first.
        What has ended stays, whatever the number. Runs that have begun are let go of only with `sure`; without it the answer says what would be lost, and nothing is done."""
        law, n, start, wanted = self.law(str(given["law"]))["id"], int(given["n"]), str(given.get("start") or "empty"), int(given["seeds"])
        if law in laws.RETIRED or start not in run_path.STARTS:
            raise ValueError("no such law or start here")
        if not 8 <= n <= 32768 or not 0 <= wanted <= SEEDS_AT_MOST:
            raise ValueError(f"choose between 0 and {SEEDS_AT_MOST:,} seeds, at a size between 8 and 32,768")
        with self.lock:
            held = self.store.ask("SELECT id, seed, status, first, goes IS NOT NULL AS begun, had FROM runs WHERE law=? AND n=? AND start=? AND engine=? AND status IN ('done', 'queued', 'running', 'paused')", law, n, start, OWN_ENGINE)
            there = [row for row in held if self.stopping.get(row["id"]) != "cancelled"]
            ended = sum(row["status"] == "done" for row in there)
            if wanted > len(there):
                used, fresh, seed = {row["seed"] for row in held}, [], 0
                while len(fresh) < wanted - len(there):
                    if seed not in used:
                        fresh.append(seed)
                    seed += 1
                size = list(laws.RUNGS).index(n) if n in laws.RUNGS else 0
                rows = [(law, n, seed, start, OWN_ENGINE, 0, 0.0, "floor", at // SEEDS_A_ROUND * 1000 + size, self._degree(law, n, seed, start)) for at, seed in enumerate(fresh)]
                made = self.store.add_batch({"laws": [law], "sizes": [n], "first_seed": fresh[0], "seeds": len(fresh), "start": start, "engine": OWN_ENGINE, "sweeps": {}, "seconds": 0, "until": "floor"}, rows)
                self.others = (None, 0.0, [])
                return {"seeds": wanted, "asked": made["asked"], "dropped": 0, "ended": ended}
            now = {one["run"]: self._time_of(one) for one in self.workers.values() if one["run"] is not None}
            for row in there:
                row["begun"] = bool(row["begun"]) or row["id"] in now
            over = sorted((row for row in there if row["status"] != "done"), key=lambda row: (row["begun"], row["first"] > 0, -row["seed"]))[:len(there) - wanted]
            lost = [row for row in over if row["begun"]]
            if lost and given.get("sure") is not True:
                return {"seeds": len(there), "asked": 0, "dropped": 0, "ended": ended, "would_drop": len(over), "begun": len(lost), "seconds": round(sum(now.get(row["id"], row["had"]) for row in lost), 1)}
            if over:
                self.line({"do": "stop", "runs": [row["id"] for row in over]})
            return {"seeds": len(there) - len(over), "asked": 0, "dropped": len(over), "ended": ended}

    def stop(self, given: dict) -> dict:
        """what: 'pause' keeps the queue and saves the running runs; 'batch' and 'run' let go of theirs for good; 'all' lets go of everything waiting."""
        what = str(given.get("what"))
        with self.lock:
            if what == "pause":
                self.paused = True
                self.store.do("UPDATE runs SET first=0 WHERE first>0")
                for one in self.workers.values():
                    self._stop_run(one.get("run"), "queued")
                return {"paused": True}
            if what == "go":
                self._go_on()
                return {"paused": False}
            return {"let_go": self.line({"do": "stop", **({"all": True} if what == "all" else {what: given.get("id")})})["runs"]}

    @staticmethod
    def _chosen(given: dict) -> tuple[str, tuple]:
        """Which runs are meant: `cells`, every run of a law at a size, whatever its start and engine; those of a `law`; those of a `batch`; one `run`; or `all`."""
        if "cells" in given:
            cells = [(str(law), int(n)) for law, n in given["cells"]]
            if not cells:
                raise ValueError("choose at least one law and size")
            return f"(law, n) IN (VALUES {', '.join('(?, ?)' for _cell in cells)})", tuple(value for cell in cells for value in cell)
        if "runs" in given:
            return f"id IN ({', '.join(str(int(run)) for run in given['runs'])})", ()
        if "law" in given:
            return "law=?", (str(given["law"]),)
        for key, column in (("batch", "batch"), ("run", "id")):
            if key in given:
                return f"{column}=?", (int(given[key] or 0),)
        if given.get("all") is True:
            return "1=1", ()
        raise ValueError("say which runs")

    def line(self, given: dict) -> dict:
        """do: 'pause' sets the runs chosen aside, each at its move, until they are let go on; 'go' puts those back in line; 'stop' lets go of them for good. Those that have ended stay as they are."""
        do, (where, values) = str(given.get("do")), self._chosen(given)
        if do not in ("pause", "go", "stop"):
            raise ValueError("runs can be paused, let go on or stopped")
        with self.lock:
            under_way = [row["id"] for row in self.store.ask(f"SELECT id FROM runs WHERE status='running' AND {where}", *values)]
            if do == "go":
                moved = self.store.do(f"UPDATE runs SET status='queued' WHERE status='paused' AND {where}", *values)
                for run in under_way:
                    if self.stopping.get(run) == "paused":
                        self.stopping[run] = "queued"
                        moved += 1
            else:
                then = "paused" if do == "pause" else "cancelled"
                if do == "stop":
                    for row in self.store.ask(f"SELECT id FROM runs WHERE status IN ('queued', 'paused') AND goes IS NOT NULL AND {where}", *values):
                        worker.state_file(self.data, row["id"]).unlink(missing_ok=True)
                moved = self.store.do(f"UPDATE runs SET status='{then}', first=0 WHERE status IN {"('queued')" if do == "pause" else "('queued', 'paused')"} AND {where}", *values)
                for run in under_way:
                    if self.stopping.get(run) not in ("cancelled", then):
                        self.store.do("UPDATE runs SET first=0 WHERE id=?", run)
                        self._stop_run(run, then)
                        moved += 1
            self.others, self.kept = (None, 0.0, []), (0.0, {})
        return {"runs": moved}

    def look_at_line(self, given: dict) -> dict:
        """What stopping the runs of these cells would cost: ?cells=d6:64,d6:256."""
        where, values = self._chosen({"cells": [cell.rsplit(":", 1) for cell in given.get("cells", "").split(",") if cell]})
        with self.lock:
            [found] = self.store.ask(f"SELECT COUNT(*) AS runs, COALESCE(SUM(status='running' OR goes IS NOT NULL), 0) AS begun, COALESCE(SUM(had), 0) AS seconds FROM runs WHERE status IN {OPEN} AND {where}", *values)
            now = {row["id"] for row in self.store.ask(f"SELECT id FROM runs WHERE status='running' AND {where}", *values)}
            found["seconds"] = round(found["seconds"] + sum(self._time_of(one) - one["had"] for one in self.workers.values() if one["run"] in now), 1)
        return found

    def _go_on(self) -> None:
        if self.paused:
            self.moving = time.time()
        self.paused = False

    def _stop_run(self, run: int | None, then: str) -> None:
        if run is not None:
            if then not in ("queued", "turn") or self.stopping.get(run) not in ("paused", "cancelled"):  # what was asked by hand of a run that is still being saved holds
                self.stopping[run] = then
            self.stop_file(run).touch()

    def stop_file(self, run: int) -> Path:
        return self.data / "tmp" / f"{run}.stop"

    def delete(self, given: dict) -> dict:
        batch = int(given["batch"])
        if self.store.ask("SELECT id FROM runs WHERE batch=? AND status='running' LIMIT 1", batch):
            raise ValueError("that batch still runs: stop it first")
        gone = self.store.drop_runs("batch=?", batch)
        self._drop_files(gone)
        return {"deleted": len(gone)}

    def set_workers(self, count: int) -> dict:
        self.wanted = max(1, min(256, int(count)))
        self.store.put("workers", self.wanted)
        return {"workers": self.wanted}

    # ---- the workers

    def _start_worker(self) -> None:
        self.numbers += 1
        mine, theirs = self.context.Pipe()
        process = self.context.Process(target=worker.work, args=(self.numbers, theirs, self.told, str(self.data), 5), daemon=True, name=f"lab-worker-{self.numbers}")
        process.start()
        theirs.close()
        self.workers[self.numbers] = {"process": process, "pipe": mine, "ready": False, "run": None, "goes": None}

    def look_after(self) -> None:
        while not self.closing:
            try:
                kind, number, found = self.told.get(timeout=0.2)
                with self.lock:
                    self._heard(kind, number, found)
            except queue.Empty:
                pass
            except Exception as failed:  # noqa: BLE001
                print("lab:", type(failed).__name__, failed, flush=True)
            with self.lock:
                self._keep_the_workers()
                self._hand_out()
                self._forget_the_watched()
                self._clear_away()
                self._race()

    def _heard(self, kind: str, number: int, found) -> None:
        one = self.workers.get(number)
        if one is None:
            return
        if kind == "ready":
            one["ready"] = True
            return
        run = found[0]
        if kind in ("goes", "looks"):
            if one["run"] == run:
                self._merge(one, found[1])
            return
        then = self.stopping.pop(run, None)
        self.stop_file(run).unlink(missing_ok=True)
        if kind == "done":
            self.store.finish(run, found[1], found[2])
            self.done_lately = [*self.done_lately[-400:], (time.time(), float(found[1]["wall"]))]
        elif kind == "stopped":
            if found[1] is not None and found[2] is not None:
                self.store.keep_how_it_goes(run, found[1], found[2])
            self.store.do("UPDATE runs SET status=?, began=NULL, turns=turns+?, had=? WHERE id=?", "queued" if then in (None, "turn") else then, int(then == "turn"), self._time_of(one), run)
            if then == "cancelled":
                worker.state_file(self.data, run).unlink(missing_ok=True)
        else:
            self.store.do("UPDATE runs SET status='failed', ended=?, error=? WHERE id=?", time.time(), f"{found[1]}\n\n{found[2]}", run)
        one.update(run=None, goes=None)

    def _keep_the_workers(self) -> None:
        for number, one in list(self.workers.items()):
            if not one["process"].is_alive():
                if one["run"] is not None and self.leaving:  # goes on from its last saved state at the next start
                    then = self.stopping.get(one["run"])
                    self.store.do("UPDATE runs SET status=?, began=NULL WHERE id=?", then if then in ("paused", "cancelled") else "queued", one["run"])
                elif one["run"] is not None:
                    self.store.do("UPDATE runs SET status='failed', ended=?, error=? WHERE id=?", time.time(), f"its worker ended with code {one['process'].exitcode}", one["run"])
                del self.workers[number]
        wanted = 0 if self.racing is not None else self._own_cores()
        while len(self.workers) < wanted and not self.leaving:
            self._start_worker()
        spare = len(self.workers) - self._own_cores()
        if spare > 0 and self.study.takes():  # the study needs these cores: runs under way are saved, and go on when it is done
            idle = sum(one["run"] is None for one in self.workers.values())
            busy = [one for one in self.workers.values() if one["run"] is not None and one["run"] not in self.stopping]
            coming = sum(one["run"] in self.stopping for one in self.workers.values() if one["run"] is not None)
            for one in busy[:max(0, spare - idle - coming)]:
                self._stop_run(one["run"], "queued")
        for number, one in sorted(self.workers.items(), reverse=True):
            if spare > 0 and one["run"] is None and one["ready"]:
                one["pipe"].send(None)
                one["process"].join(2)
                del self.workers[number]
                spare -= 1

    def _own_cores(self) -> int:
        """What the study leaves to the runs."""
        return max(0, self.wanted - self.study.takes())

    def _hand_out(self) -> None:
        if self.leaving or self.race_wanted is not None or self.racing is not None or len(self.workers) > self._own_cores():
            return
        [ahead] = self.store.ask("SELECT COUNT(*) AS count FROM runs WHERE status='queued' AND first>0")
        if ahead["count"]:
            self._make_room(ahead["count"])
        if self.paused and not ahead["count"]:
            return
        if not self.paused:
            self._take_turns()
        among = " AND first>0" if self.paused else ""  # a pause holds everything but the runs that were put first after it
        for one in self.workers.values():
            if not one["ready"] or one["run"] is not None:
                continue
            found = self.store.ask(f"SELECT id, law, n, seed, start, engine, sweeps, seconds, until, turns, first, had, degree, goes FROM runs WHERE status='queued'{among} ORDER BY first DESC, near DESC, turns, place, batch DESC, id LIMIT 1")
            if not found:
                return
            [row] = found
            self.store.do("UPDATE runs SET status='running', began=? WHERE id=?", time.time(), row["id"])
            had, before = row.pop("had"), row.pop("goes")  # as it was when it was set aside, until its worker has more to tell
            goes_on = worker.state_file(self.data, row["id"]).is_file()  # else it begins anew
            one.update(run=row["id"], goes=json.loads(before) if before and goes_on else None, began=time.time(), since=time.time(), had=had if goes_on else 0.0, job=row)
            one["pipe"].send(dict(row, law=laws.at_size(self.law(row["law"]), int(row["n"])), stop_file=str(self.stop_file(row["id"])), watched=str(self.watch_file(row["id"])), now=str(self.now_file(row["id"]))))

    def _take_turns(self) -> None:
        """A run may need hours. While others wait that have had no more turns than it has now had, it gives way when its slot is over, and goes on from the same move in its next one. Else it goes straight into its next slot.
        One that stands at the lowest energy just then has little left to do, and gets three times as long before it has to go."""
        due = [one for one in self.workers.values() if one["run"] is not None and one["run"] not in self.stopping and not one["job"]["first"] and time.time() - one["began"] > self._slot(one)]
        if due:
            [least] = self.store.ask("SELECT MIN(turns) AS turns, COUNT(*) AS count FROM runs WHERE status='queued'")
            for at, one in enumerate(sorted(due, key=lambda one: -one["job"]["turns"])):
                if at < least["count"] and least["turns"] <= one["job"]["turns"] + 1:
                    self._stop_run(one["run"], "turn")
                else:
                    self._stay(one, least["count"] > 0)

    def _stay(self, one: dict, others_wait: bool) -> None:
        one["began"] = time.time()
        if others_wait:
            one["job"]["turns"] += 1
            self.store.do("UPDATE runs SET turns=? WHERE id=?", one["job"]["turns"], one["run"])

    # ---- the engine race, alone on the machine

    def ask_race(self, given: dict) -> dict:
        names, sizes = [str(name) for name in given.get("laws") or []], sorted({int(n) for n in given.get("sizes") or []})
        if self.race_wanted is not None or self.racing is not None:
            raise ValueError("a race is under way")
        if not names or not sizes or any(n not in laws.RUNGS for n in sizes):
            raise ValueError("choose at least one law and one base size")
        self.race_wanted = self._race_asked(given, names, sizes)
        return {"waiting": True}

    def _race_asked(self, given: dict, names: list, sizes: list) -> dict:
        starts, seconds, seeds = [start for start in bench.STARTS if start in (given.get("starts") or bench.STARTS)], int(given.get("seconds") or 30), int(given.get("seeds") or 3)
        if not starts or seconds not in bench.SECONDS or seeds not in bench.SEEDS:
            raise ValueError("choose a start, and a time and a number of seeds from the lists")
        return {"laws": [self.law(name) for name in names], "sizes": sizes, "starts": starts, "seconds": seconds, "seeds": seeds}

    def race_length(self, given: dict) -> dict:
        """How long the race asked for can take at most."""
        names, sizes = [name for name in given.get("laws", "").split(",") if name], [int(n) for n in given.get("sizes", "").split(",") if n]
        asked = self._race_asked({"starts": [one for one in given.get("starts", "").split(",") if one] or ["none"], "seconds": given.get("seconds"), "seeds": given.get("seeds")}, names, sizes)
        return {"seconds": bench.longest(asked, self.wanted) if names and sizes else 0, "cores": self.wanted}

    def _race(self) -> None:
        if self.race_wanted is not None and self.racing is None:
            for one in self.workers.values():
                if one["run"] is not None and one["run"] not in self.stopping:
                    self._stop_run(one["run"], "queued")
            if any(one["run"] is not None for one in self.workers.values()):
                return
            asked, self.race_wanted = self.race_wanted, None
            self.racing = {**bench.begin(asked, self.wanted, self.context), "rows": [], "began": time.time(), "at_most": bench.longest(asked, self.wanted), "asked": {**asked, "laws": [law["id"] for law in asked["laws"]]}}
        if self.racing is None:
            return
        while True:
            try:
                kind, found = self.racing["told"].get_nowait()
            except queue.Empty:
                break
            if kind == "row":
                self.racing["rows"].append(found)
            else:
                self.racing["left"] -= 1
        if self.racing["left"] <= 0:
            self._end_race(None)
        elif not any(process.is_alive() for process in self.racing["processes"]) and self.racing["told"].empty():
            self._end_race("its processes ended by themselves; the lab's own window says why")

    def _end_race(self, error: str | None) -> None:
        held, self.racing = self.racing, None
        for process in held["processes"]:
            process.join(2)
        if held["rows"] or error:
            again = {(row["law"], row["n"]) for row in held["rows"]}  # of a law and a size raced again nothing older stays: other times, or other numbers of seeds, do not go together
            kept = [row for row in (self.store.get("race_lowest") or {}).get("rows", []) if (row["law"], row["n"]) not in again]
            self.store.put("race_lowest", {"rows": kept + held["rows"], "processor": self.processor, "made": time.time(), "seconds": round(time.time() - held["began"], 1), "error": error})

    def stop_race(self) -> dict:
        with self.lock:
            self.race_wanted = None
            if self.racing is not None:
                for process in self.racing["processes"]:
                    process.kill()
                self._end_race("stopped by hand")
        return {"stopped": True}

    def race_told(self, law: str) -> dict:
        """The last race under a law, with what the one under way has found so far."""
        live, held = list(self.racing["rows"]) if self.racing else [], self.store.get("race_lowest") or {"rows": []}
        again = {(row["law"], row["n"]) for row in live}
        rows = [row for row in held["rows"] if (row["law"], row["n"]) not in again] + live
        return dict(held, laws=sorted({row["law"] for row in rows}), rows=[row for row in rows if row["law"] == law])

    # ---- what the page asks

    def state(self) -> dict:
        with self.lock:
            counts, cells = self._by_cell()
            running = []
            for number, one in sorted(((number, one) for number, one in self.workers.items() if one["run"] is not None and one["job"]["law"] not in self.gone), key=lambda each: (-each[1]["job"]["first"], each[0])):  # those put first on top, the last of them before the others, as in the line
                running.append({"worker": number, **{key: one["job"][key] for key in ("id", "law", "n", "seed", "start", "engine", "sweeps", "seconds", "until", "turns", "first", "degree")}, "elapsed": round(time.time() - one["began"], 1), "total": round(self._time_of(one), 1),
                                "slot": self._slot(one), "stopping": one["run"] in self.stopping, "goes": one["goes"]})
            live, race = sum(one["ready"] for one in self.workers.values()), None
            if self.racing is not None or self.race_wanted is not None:
                race = {"waiting": self.racing is None, "rows": len(self.racing["rows"]) if self.racing else 0, "asked": self.racing["asked"] if self.racing else None, "at_most": self.racing["at_most"] if self.racing else None, "elapsed": round(time.time() - self.racing["began"], 1) if self.racing else 0}
        batches = []
        for row in self.store.ask("SELECT b.id, b.made, b.asked, b.note, COUNT(r.id) AS runs, SUM(r.status='done') AS done, SUM(r.status='queued') AS queued, SUM(r.status='running') AS running, SUM(r.status='paused') AS paused, SUM(r.status='failed') AS failed, "
                                  "SUM(r.status='cancelled') AS cancelled FROM batches b JOIN runs r ON r.batch=b.id GROUP BY b.id ORDER BY b.id DESC LIMIT 40"):
            batches.append(dict(row, asked=json.loads(row["asked"])))
        return {"identity": self.identity, "processor": self.processor, "cores": self.cores, "threads": self.threads, "workers": {"wanted": self.wanted, "live": live}, "paused": self.paused, "counts": counts, "line": cells, "kept": self._kept(), "running": running,
                "batches": batches, "race": race, "study": {"on": self.study.asked["on"], "takes": self.study.takes(), "stage": self.study.note.get("stage")}, "left_seconds": self._left(), "laws": [self.told_of(law) for law in self.laws()], "examples": [{key: value for key, value in self.told_of(law).items() if key in ("name", "aims", "formula", "card")} for law in laws.EXAMPLES],
                "engines": self.engines, "rungs": list(laws.RUNGS), "starts": list(run_path.STARTS), "at": time.time()}

    def _by_cell(self) -> tuple[dict, list[dict]]:
        """How many runs there are of each status, in all and of each law at each size from each start; `own`: made with the engines the grid asks for. One that is being saved to be paused counts as paused already, and one that is let go of no more."""
        counts, cells = {}, {}
        for row in self.store.ask("SELECT law, n, start, engine, status, COUNT(*) AS count FROM runs GROUP BY law, n, start, engine, status"):
            counts[row["status"]] = counts.get(row["status"], 0) + row["count"]
            cell = cells.setdefault((row["law"], row["n"], row["start"], row["engine"] == OWN_ENGINE), {"law": row["law"], "n": row["n"], "start": row["start"], "own": row["engine"] == OWN_ENGINE, "queued": 0, "running": 0, "paused": 0, "done": 0})
            cell[row["status"]] = cell.get(row["status"], 0) + row["count"]
        for one in self.workers.values():
            then = self.stopping.get(one["run"])
            if then in ("paused", "cancelled"):
                cell = cells[one["job"]["law"], one["job"]["n"], one["job"]["start"], one["job"]["engine"] == OWN_ENGINE]
                cell["running"] -= 1
                cell[then] = cell.get(then, 0) + 1
        return counts, list(cells.values())

    @staticmethod
    def _time_of(one: dict) -> float:
        """All the time a running run has had so far: in its earlier slots, and since it came in now."""
        return one["had"] + time.time() - one["since"]

    def _kept(self) -> dict:
        """What the CSV holds, whatever the engine and the start: the runs that have ended, those that have begun, and the processor time of both."""
        until, held = self.kept
        if perf_counter() >= until:
            asked = perf_counter()
            [held] = self.store.ask("SELECT COALESCE(SUM(status='done'), 0) AS ended, COALESCE(SUM(status<>'done'), 0) AS begun, COALESCE(SUM(CASE WHEN status='done' THEN json_extract(result, '$.cpu_run') + COALESCE(json_extract(result, '$.cpu_probes'), 0) "
                                    "ELSE json_extract(goes, '$.cpu') END), 0) AS seconds FROM runs WHERE status='done' OR status IN ('queued', 'running', 'paused') AND goes IS NOT NULL")
            self.kept = (perf_counter() + KEPT_HOLDS + 20 * (perf_counter() - asked), held)
        return held

    def _left(self) -> float | None:
        """From the mean of the runs already made in each cell; None while a cell that waits has none, or has no limit: nobody can tell how long such a run takes."""
        waiting = self.store.ask("SELECT law, n, engine, start, sweeps, seconds, COUNT(*) AS count FROM runs WHERE status IN ('queued', 'running') GROUP BY law, n, engine, start, sweeps, seconds")
        if not waiting:
            return 0.0
        took = {(row["law"], row["n"], row["engine"], row["start"], row["sweeps"], row["seconds"]): row["mean"] for row in
                self.store.ask("SELECT law, n, engine, start, sweeps, seconds, AVG(ended-began) AS mean FROM runs WHERE status='done' GROUP BY law, n, engine, start, sweeps, seconds")}
        total = 0.0
        for row in waiting:
            if not row["sweeps"] and not row["seconds"]:
                return None
            mean = took.get((row["law"], row["n"], row["engine"], row["start"], row["sweeps"], row["seconds"]))
            if mean is None:
                return None
            total += mean * row["count"]
        return total / max(1, self.wanted)

    def seeds_of(self, engine: str, start: str, law: str | None = None, n: int | None = None, *, curves: bool = False) -> list[dict]:
        """One row a seed of each cell and start: its run without a limit if that is done, else the one that has gone furthest, done or not."""
        starts = self._starts(start)
        with self.lock:
            live = {one["run"]: one["goes"] for one in self.workers.values() if one["run"] is not None and one["goes"]}
        best: dict = {}
        where, values = ("", ()) if law is None else (" AND law=? AND n=?", (law, n))
        for row in self.store.ask(f"SELECT id, law, n, seed, start, degree, sweeps, seconds, until, status, first, result, goes{', curve' if curves else ''} FROM runs WHERE status IN ('done', 'queued', 'running', 'paused') AND engine=? AND start IN ({', '.join('?' for _start in starts)}){where}", engine, *starts, *values):
            row["result"] = json.loads(row["result"]) if row["result"] else None
            row["goes"] = live.get(row["id"]) or (json.loads(row["goes"]) if row["goes"] else None)
            whole = row["status"] == "done" and not row["sweeps"] and not row["seconds"]
            rank = (whole, (row["result"] or row["goes"] or {}).get("sweeps", -1), row["id"])
            key = (row["law"], row["n"], row["seed"], row["start"])
            if key not in best or rank > best[key][0]:
                best[key] = (rank, row)
        return [row for _key, (_rank, row) in sorted(best.items(), key=lambda one: one[0][2])]

    def summary(self, engine: str, start: str) -> dict:
        cells: dict = {}
        for row in self.seeds_of(engine, start):
            cell = cells.setdefault((row["law"], row["n"]), {"law": row["law"], "n": row["n"], "runs": [], "going": [], "asked": 0, "paused": 0, "by_start": {}})
            cell["asked"] += 1
            cell["by_start"][row["start"]] = cell["by_start"].get(row["start"], 0) + 1
            cell["paused"] += row["status"] == "paused"
            if row["result"] is not None:
                cell["runs"].append((row, row["result"]))
            elif row["goes"] is not None:
                cell["going"].append((row, row["goes"]))
        return {"engine": engine, "start": start, "cells": [self.cell_of(cell) for cell in cells.values()]}

    @staticmethod
    def cell_of(cell: dict) -> dict:
        def middle(values, digits):
            values = [value for value in values if value is not None]
            return round(statistics.median(values), digits) if values else None
        n, results, going = cell["n"], [result for _row, result in cell["runs"]], [goes for _row, goes in cell["going"]]
        def ends_of(start: str | None = None) -> list:
            ends: dict[str, int] = {}
            thin: dict[str, int] = {}
            for row, result in cell["runs"]:
                if start in (None, row["start"]):
                    ends[result["end"]] = ends.get(result["end"], 0) + 1
                    thin[result["end"]] = thin.get(result["end"], 0) + is_thin(result)
            on_their_way = sum(start in (None, row["start"]) for row, _goes in cell["going"])
            return [(end, count, thin[end]) for end, count in sorted(ends.items(), key=lambda one: (one[0] in NOT_THERE, -one[1]))] + ([("still going", on_their_way, 0)] if on_their_way else [])
        order = ends_of()
        by_start = [{"start": start, "asked": asked, "reached": sum(result["reached"] for row, result in cell["runs"] if row["start"] == start), "ends": ends_of(start)} for start, asked in sorted(cell["by_start"].items())]
        probes = {}
        for probe in run_path.PROBES:
            good = [result["probes"][probe]["value"] for result in results if result["probes"][probe]["valid"]]
            refused: dict[str, int] = {}
            for result in results:
                if not result["probes"][probe]["valid"]:
                    name = result["probes"][probe]["refusal"] or "refused"
                    refused[name] = refused.get(name, 0) + 1
            probes[probe] = {"read": len(good), "of": len(results), "middle": middle(good, 3), "low": round(min(good), 3) if good else None, "high": round(max(good), 3) if good else None, "refused": sorted(refused.items(), key=lambda one: -one[1])[:3],
                             **({said: middle([result["probes"][probe]["value"] for result in results if result["probes"][probe]["valid"] and is_thin(result) is wanted], 3) for said, wanted in (("thick", False), ("thin", True))} if any(map(is_thin, results)) else {})}
        bent = [result["curvature"] for result in results if result.get("curvature") is not None]
        cubes = [result["cubes"]["cubes_a_node"] for result in results if result.get("cubes")]
        there = [result for result in results if result["reached"]]
        return {"law": cell["law"], "n": n, "asked": cell["asked"], "paused": cell["paused"], "going_paused": sum(row["status"] == "paused" for row, _goes in cell["going"]), "runs": len(results), "going": len(going), "reached": len(there), "ends": order, "by_start": by_start,
                "points": [{"id": row["id"], "seed": row["seed"], "start": row["start"], "degree": row["degree"], "above": None if result["above"] is None else round(result["above"] / n, 5), "end": result["end"], **({"made_of": [[one["is"], one["nodes"], one.get("round"), one.get("long")] for one in result["made_of"]], "thin": is_thin(result)} if result.get("made_of") else {}), "cpu": result["cpu_run"], "sweeps": result["sweeps"]} for row, result in cell["runs"]]
                + [{"id": row["id"], "seed": row["seed"], "start": row["start"], "degree": row["degree"], "above": None if goes["above"] is None else round(goes["above"], 5), "end": "still going", "cpu": goes["cpu"], "sweeps": goes["sweeps"], "going": True, "looks": goes.get("looks", leaning.OPEN), "share": goes.get("share", 0), "running": row["status"] == "running", "paused": row["status"] == "paused", "first": row["first"] > 0} for row, goes in cell["going"]],
                "above_middle": middle([*(result["above"] / n for result in results if result["above"] is not None), *(goes["above"] for goes in going)], 5),
                "cpu_middle": middle([*(result["cpu_run"] for result in results), *(goes["cpu"] for goes in going)], 2), "cpu_floor_middle": middle([result["cpu_run"] for result in there], 2),
                "cpu_total": round(sum(result["cpu_run"] + result["cpu_probes"] for result in results) + sum(goes["cpu"] for goes in going), 1), "sweeps_middle": middle([one["sweeps"] for one in (*results, *going)], 0),
                "sweeps_floor_middle": middle([result["sweeps"] for result in there], 0), "probes": probes, "curvature": {"middle": middle(bent, 4), "low": min(bent), "high": max(bent)} if bent else None,
                "cubes": {"middle": middle(cubes, 4), "high": max(cubes)} if cubes else None, "right_degree": round(statistics.mean(right), 4) if (right := [result["right_degree"] for result in results if result["right_degree"] is not None]) else None,
                "limits": sorted({row["sweeps"] for row, _found in (*cell["runs"], *cell["going"])})}

    def curves(self, law: str, n: int, engine: str, start: str) -> dict:
        out = []
        for row in self.seeds_of(engine, start, law, n, curves=True)[:200]:
            if row["result"] is not None:
                out.append({"id": row["id"], "seed": row["seed"], "start": row["start"], "degree": row["degree"], "curve": json.loads(row["curve"]), "floor": row["result"]["floor_a_node"]})
            elif row["goes"] is not None:
                out.append({"id": row["id"], "seed": row["seed"], "start": row["start"], "degree": row["degree"], "curve": row["goes"]["curve"], "floor": row["goes"]["floor_a_node"], "going": True})
        return {"curves": out}

    def run(self, run: int) -> dict:
        found = self.store.ask("SELECT id, batch, law, n, seed, start, degree, engine, sweeps, seconds, until, turns, first, status, began, ended, error, result, curve, goes, edges FROM runs WHERE id=?", run)
        if not found:
            raise ValueError("no such run")
        [row] = found
        edges = row.pop("edges")
        with self.lock:
            live = next((one["goes"] for one in self.workers.values() if one["run"] == run and one["goes"]), None)
        if live:
            row["goes"] = json.dumps(live)
        words = leaning.read(row["n"], unpacked(edges), self.law(row["law"]))["words"] if edges is not None else None
        row["error"] = (row["error"] or "").split("\n")[0] or None  # the rest names files of this machine; the Run page tells it to who signs in
        return dict(row, words=words, result=json.loads(row["result"]) if row["result"] else None, goes=json.loads(row["goes"]) if row["goes"] else None, curve=json.loads(row["curve"]) if row["curve"] else None)

    def table(self) -> str:
        out = io.StringIO()
        sheet = csv.writer(out)
        sheet.writerow(["run", "law", "law_hash", "formula", "beta", "n", "seed", "start", "start_mean_degree", "engine", "sweep_limit", "sweeps", "stopped_because", "reached_floor", "end", "energy_a_node", "floor_a_node", "above_floor", "mean_degree", "share_at_target_degree", "pieces", "made_of", "thin", "changes",
                        "cpu_seconds", "probe_seconds", *[f"{probe}{part}" for probe in run_path.PROBES for part in ("", "_refusal")], "curvature", "cubes_a_node", "lab_build"])
        held = {law["id"]: law for law in self.laws(every=True)}
        marks = {name: laws.in_four(laws.whole_name(law)) for name, law in held.items()}
        for row in self.store.ask("SELECT id, law, n, seed, start, degree, engine, sweeps, result, goes FROM runs WHERE status='done' OR status IN ('queued', 'running', 'paused') AND goes IS NOT NULL ORDER BY law, n, seed, id"):
            law = held[row["law"]]
            if row["result"] is None:
                goes = json.loads(row["goes"])
                sheet.writerow([row["id"], row["law"], marks[row["law"]], laws.formula(law), laws.at_size(law, row["n"])["beta"], row["n"], row["seed"], row["start"], 0 if row["start"] == "empty" else row["degree"] or "", row["engine"], row["sweeps"] or "", goes["sweeps"], "still going", 0, "still going", goes["energy_a_node"], goes["floor_a_node"],
                                "" if goes["above"] is None else round(goes["above"] * row["n"], 6), goes["mean_degree"], "", "", "", "", goes["changes"], goes["cpu"]])
                continue
            result = json.loads(row["result"])
            sheet.writerow([row["id"], row["law"], marks[row["law"]], laws.formula(law), laws.at_size(law, row["n"])["beta"], row["n"], row["seed"], row["start"], 0 if row["start"] == "empty" else row["degree"] or "", row["engine"], row["sweeps"] or "", result["sweeps"], result["reason"], int(result["reached"]), result["end"], result["energy_a_node"],
                            result["floor_a_node"], result["above"], result["mean_degree"], result["right_degree"], result["pieces"], pieces.words(result.get("made_of")), int(is_thin(result)) if result.get("made_of") else "", result["changes"], result["cpu_run"], result["cpu_probes"],
                            *[value for probe in run_path.PROBES for value in (result["probes"][probe]["value"], result["probes"][probe]["refusal"])], result.get("curvature"), (result.get("cubes") or {}).get("cubes_a_node"), result.get("lab_build")])
        return out.getvalue()

    def close(self) -> None:
        with self.lock:
            self.leaving = True  # nothing is handed out any more, not even the runs that were put first
            for one in self.workers.values():
                self._stop_run(one["run"], "queued")
        self.study.close()
        until = time.time() + 120
        while time.time() < until and any(one["run"] is not None and one["process"].is_alive() for one in self.workers.values()):
            time.sleep(0.1)
        self.closing = True
        for one in self.workers.values():
            try:
                one["pipe"].send(None)
            except OSError:
                pass
        if self.racing is not None:
            self.racing["process"].kill()


class Answers(BaseHTTPRequestHandler):
    lab: Lab
    door: Door
    shared: Shared
    hosts: set[str]
    base = ""  # the path the page stands under, where a proxy passes it on
    timeout = 60  # seconds that a connection may say nothing
    protocol_version = "HTTP/1.1"
    TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".woff2": "font/woff2"}
    JSON = "application/json; charset=utf-8"
    GUARDS = {"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
              "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"}
    FOR_ADMIN = {"/api/failed", "/api/line"}

    def log_message(self, *_given) -> None:
        pass

    def _head(self, code: int, kind: str, size: int, more: dict) -> None:
        self.send_response(code)
        if code != 304:
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(size))
        for name, value in {**self.GUARDS, **more}.items():
            self.send_header(name, value)
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()

    def _json(self, found, code: int = 200) -> None:
        body = json.dumps(found, separators=(",", ":")).encode("utf-8")
        self._head(code, self.JSON, len(body), {"Cache-Control": "no-store"})
        self.wfile.write(body)

    def _hand_out(self, answer: Answer) -> None:
        more = {"Cache-Control": "no-cache", "ETag": answer.tag, "Vary": "Accept-Encoding", **answer.more}
        if answer.tag in (self.headers.get("If-None-Match") or ""):
            return self._head(304, answer.kind, 0, more)
        pressed = answer.pressed if "gzip" in (self.headers.get("Accept-Encoding") or "") else None
        body = pressed or answer.body
        self._head(200, answer.kind, len(body), {**more, **({"Content-Encoding": "gzip"} if pressed else {})})
        self.wfile.write(body)

    def _fit(self) -> bool:
        """Is it for this lab, and is its end known? What is left unread of a request would be taken for the next one, which behind a proxy may be another visitor's."""
        size = self.headers.get("Content-Length") or "0"
        if self.headers.get("Transfer-Encoding") or not size.isdecimal() or self.command == "GET" and int(size):
            self.close_connection = True
            self._json({"error": "send a body with its length, and only where one belongs"}, 400)
            return False
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]").lower()
        if host in self.hosts:
            return True
        self.close_connection = True
        self._json({"error": f"this lab does not answer to {host}: start it with --allow-host {host}"}, 403)
        return False

    def _admin(self) -> bool:
        return self.door.knows(self.headers.get(DOOR_HEADER))

    def _refuse(self) -> None:
        self.close_connection = True  # with whatever it brought
        self._json({"error": "only who runs this lab can do that: sign in first"}, 403)

    def _asked(self) -> tuple[str, dict]:
        url = urlsplit(self.path)
        path = url.path[len(self.base):] or "/" if self.base and (url.path + "/").startswith(self.base + "/") else url.path
        return path, {key: value[0] for key, value in parse_qs(url.query).items()}

    def _read(self, path: str, given: dict) -> tuple | None:
        """(how many seconds the answer stands, what tells it from others, what makes it). Only what there is can be asked for, so that no one fills the room with nothing."""
        lab = self.lab

        def told(make):
            return lambda: (json.dumps(make(), separators=(",", ":")).encode("utf-8"), self.JSON)

        def one_of(name: str, usual: str, all_of) -> str:
            value = given.get(name, usual)
            if value not in all_of:
                raise ValueError(f"no {name} is named {value}")
            return value

        if path == "/api/state":
            return 1.0, (), told(lab.state)
        if path == "/api/study":
            return 2.0, (), told(lab.study.told_now)
        if path == "/api/export.csv":
            return 30.0, (), lambda: (lab.table().encode("utf-8"), "text/csv; charset=utf-8", {"Content-Disposition": f'attachment; filename="{NAME}_runs.csv"'})
        if path in ("/api/summary", "/api/curves", "/api/forecast"):
            engine, start = one_of("engine", "auto", {one["id"] for one in lab.engines}), one_of("start", TOGETHER, (TOGETHER, *run_path.STARTS))
            if path == "/api/summary":
                return 3.0, (engine, start), told(lambda: lab.summary(engine, start))
            law, n = lab.law(given["law"])["id"], int(given["n"])
            return (5.0, (law, n, engine, start), told(lambda: lab.curves(law, n, engine, start))) if path == "/api/curves" else (20.0, (law, n, engine, start), told(lambda: lab.forecast(law, n, engine, start)))
        if path in ("/api/run", "/api/live", "/api/film"):
            run = int(given["id"])
            if path == "/api/film":
                def film():
                    body, facts = lab.film(run, 0)
                    return body, "application/octet-stream", {f"X-{name}": str(value) for name, value in facts.items()}
                return 1.0, (run,), film
            return (1.0, (run,), told(lambda: lab.run(run))) if path == "/api/run" else (0.3, (run,), told(lambda: lab.live(run)))
        if path == "/api/study/ways":
            n = int(given["n"])
            return 10.0, (n,), told(lambda: {"ways": lab.study.ways_down(n)})
        if path == "/api/race":
            law = lab.law(given["law"])["id"] if given.get("law") else ""
            return 1.0, (law,), told(lambda: lab.race_told(law))
        return None

    def do_GET(self) -> None:
        if not self._fit():
            return
        path, given = self._asked()
        if path == "/api/access":
            return self._json({"admin": self._admin(), "passphrase": bool(self.door.passphrase()[0])})
        if path in self.FOR_ADMIN and not self._admin():
            return self._refuse()
        try:
            if path == "/api/line":
                return self._json(self.lab.look_at_line(given))
            if path == "/api/failed":
                return self._json({"runs": self.lab.store.ask("SELECT id, law, n, seed, engine, error FROM runs WHERE status='failed' ORDER BY id DESC LIMIT 50")})
            if path == "/api/race/length":
                return self._json(self.lab.race_length(given))
            way = self._read(path, given)
            if way:
                lasts, which, make = way
                return self._hand_out(self.shared.get((path, *which), lasts, make))
        except (KeyError, ValueError) as wrong:
            return self._json({"error": str(wrong)}, 400)
        name = "index.html" if path == "/" else path.lstrip("/")
        file = (ROOT / "web" / name).resolve()
        if file.is_file() and file.is_relative_to((ROOT / "web").resolve()):
            stamp = file.stat()
            return self._hand_out(self.shared.get(("file", str(file), stamp.st_mtime_ns, stamp.st_size), 1e9, lambda: (file.read_bytes(), self.TYPES.get(file.suffix, "application/octet-stream"))))
        return self._json({"error": "not found"}, 404)

    def do_POST(self) -> None:
        if not self._fit():
            return
        path, _given = self._asked()
        entering, size = path == "/api/enter", int(self.headers.get("Content-Length") or 0)
        if not entering and not self._admin():
            return self._refuse()
        if size > (4096 if entering else 1 << 20):
            self.close_connection = True
            return self._json({"error": "that is too long"}, 413)
        body = self.rfile.read(size)
        if "application/json" not in (self.headers.get("Content-Type") or ""):
            return self._json({"error": "send JSON"}, 415)
        lab = self.lab
        try:
            given = json.loads(body or b"{}")
            if not isinstance(given, dict):
                raise ValueError("send an object")
            if entering:
                return self._json(self.door.enter(given))
            ways = {"/api/start": lab.ask_for, "/api/stop": lab.stop, "/api/line": lab.line, "/api/seeds": lab.seeds, "/api/delete": lab.delete, "/api/workers": lambda asked: lab.set_workers(asked["count"]), "/api/race": lab.ask_race, "/api/race/stop": lambda _asked: lab.stop_race(),
                    "/api/law": lab.add_law, "/api/law/look": lab.look_at_law, "/api/law/keep": lab.keep_law, "/api/first": lab.first, "/api/grow": lab.grow, "/api/study": lab.study.set, "/api/study/forget": lambda _asked: lab.study.forget(), "/api/law/drop": lab.drop_law}
            if path not in ways:
                return self._json({"error": "not found"}, 404)
            found = ways[path](given)
            self.shared.forget()
            return self._json(found)
        except Shut as shut:
            return self._json({"error": str(shut)}, shut.code)
        except (KeyError, TypeError, ValueError) as wrong:
            return self._json({"error": str(wrong) or type(wrong).__name__}, 400)


def address(host: str, port: int) -> str:
    """Where the page is, from this machine. In numbers, for the lab listens on 127.0.0.1 alone: a browser may take "localhost" for ::1 and find nothing there, or something else."""
    return f"http://{'127.0.0.1' if host in ('', '0.0.0.0', 'localhost') else host}:{port}"


def show(url: str) -> bool:
    """Opens the page in the browser of whoever sits at this machine; does nothing where there is no screen, as over ssh."""
    if sys.platform.startswith("linux"):
        if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
            return False
        opener = shutil.which("xdg-open")
        if opener:  # on its own, so that Ctrl+C here leaves it be, and silent, for browsers talk
            subprocess.Popen([opener, url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            return True
    return webbrowser.open(url)


def host_of(given: str) -> str:
    """The name alone, also of a whole address: https://example.org/research is example.org."""
    return (urlsplit(given if "//" in given else f"//{given}").hostname or "").lower()


def serve(port: int, host: str, allowed: list[str], workers: int | None, data: Path = DATA, go: bool = False, browser: bool = True, base: str = "") -> None:
    try:
        server = ThreadingHTTPServer((host, port), Answers)
    except OSError:  # before anything touches the runs: two labs must not share a folder
        raise SystemExit(f"port {port} is taken. If the lab still runs there, stop it with Ctrl+C first; else choose another with --port") from None
    names = {name for name in map(host_of, allowed) if name}
    lab, door = Lab(data, workers, go), Door(ROOT, data / "admin-link")
    Answers.lab, Answers.door, Answers.shared, Answers.base = lab, door, Shared(), "/" + base.strip("/") if base.strip("/") else ""
    Answers.hosts = {"localhost", "127.0.0.1", "::1", *names, *({host.lower()} - {"", "0.0.0.0", "::"})}
    server.daemon_threads = True
    url = address(host, port)
    door.write_link(url)
    phrase, file = door.passphrase()
    print(f"{NAME}, the GSD dial lab, on GSD build {lab.identity['build']}\n  {lab.processor}, {lab.cores} cores, {lab.wanted} workers\n  {url}{', and as ' + ', '.join(sorted(names)) if names else ''}\n"
          f"  Who opens it may look. To change anything, open the link in {door.link}{f', or sign in with the passphrase in {file}' if phrase else ''}\n  Ctrl+C stops it; runs under way are saved and go on at the next start", flush=True)
    signal.signal(signal.SIGINT, signal.default_int_handler)  # a shell may have started this in the background, deaf to it
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    if browser:
        threading.Thread(target=show, args=(f"{url}/#once={door.way_in()}",), daemon=True).start()  # the port is taken already, so the page waits for the line below
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nsaving the runs under way, a few seconds ...", flush=True)
    finally:
        signal.signal(signal.SIGINT, signal.SIG_IGN)  # a second Ctrl+C must not cut the saving short
        lab.close()
        door.link.unlink(missing_ok=True)
        server.server_close()
