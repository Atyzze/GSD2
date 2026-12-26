"""The engine race: who is first at the lowest energy.

Every engine begins at the same graph, the empty one or a random one, under the same law, alone on one core, and goes on until it reaches the lowest
energy a graph of that size can have, or until its time is up. What is kept is the lowest energy it had come to at every moment. All engines take a move at the same chance, so
none is luckier than another over many seeds; over a few seeds luck counts, and a lead of less than two or three times says little. The engines
of a kind make the same run from the same seed (Quiet, Sheet and Tally; and those that make every try): between those there is no luck at all, and
that they did make the same run is checked.
"""
from __future__ import annotations

import json
import math
import multiprocessing
import os
import queue
import sys
import time
import zlib

import numpy as np

from . import laws, runner
from graph_scale_dynamics.engine import engine as E
from graph_scale_dynamics.research import babe_draws, quiet_moves
from graph_scale_dynamics.scaleflow import one_shot
from graph_scale_dynamics.services.worker import engine_registry as R

SECONDS, SEEDS, STARTS = (10, 30, 120, 600), (1, 3, 5, 10), ("empty", "random")
FIRST_SEED = 1
TIMES_A_TENFOLD = 12  # how often the energy is noted
SOONEST = 0.001
OWN_NUMBERS = ("sampler", "auto")  # their random numbers are their own
CHECKED = 200  # changes compared between engines that make the same run
CLOSE = 1e-6


class Kept:
    """The lowest energy so far, at moments that stand evenly on a scale of tenfolds."""

    def __init__(self, energy: float, lowest: float | None, limit: float):
        self.limit, self.low, self.lowest, self.rows, self.reached, self.moves = limit, energy, lowest, [], None, 0.0
        self.next = SOONEST

    def tell(self, seconds: float, energy: float, moves: float = 0.0) -> bool:
        """True where this is the lowest energy there is. What comes after the time is up does not count."""
        while self.next <= min(seconds, self.limit):
            self.rows.append((self.next, self.low))
            self.next *= 10 ** (1 / TIMES_A_TENFOLD)
        self.moves = moves
        if seconds > self.limit:
            return False
        self.low = min(self.low, energy)
        if self.lowest is not None and self.reached is None and self.low <= self.lowest + CLOSE * max(1.0, abs(self.lowest)):
            self.reached = seconds
            self.rows.append((seconds, self.low))
        return self.reached is not None

    def ended(self, seconds: float) -> None:
        if self.reached is None:
            seconds = min(seconds, self.limit)
            self.tell(seconds, self.low, self.moves)
            self.rows.append((seconds, self.low))


def begins(spec: dict, n: int, seed: int, start: str) -> list[tuple[int, int]]:
    """The graph a run of this seed begins with, as GSD makes it."""
    if start == "empty":
        return []
    return [(int(u), int(v)) for u, v in one_shot.given_start_of_the_chunk(runner.policy_of(n, start)["given_start"], None, n, seed)["edges"]]


def crowded(n: int, edges) -> bool:
    """Has a node more links than the sampler holds?"""
    return len(edges) > 0 and int(np.bincount(np.asarray(edges).reshape(-1), minlength=n).max()) > babe_draws.FULLEST


def a_sweep(spec: dict, n: int, seed: int, edges) -> tuple[list, float]:
    """One sweep of the fastest engine that makes every try, where the sampler cannot go on: a node has, or is about to have, more than eight links."""
    found = R.simulate_of(runner.best_base())(spec, n, seed, record_points=2, target_sweeps=1, given_start={"name": "given", "family": "given", "edges": edges}, only="given")
    [chain] = found["sampling_checkpoint"]["chains"]
    return [(int(u), int(v)) for u, v in chain["edge_list"]], float(chain["energy"])


def skips(name: str, module, spec: dict, n: int, seed: int, seconds: float, kept: Kept, edges: list) -> str:
    """One engine that skips refused moves, by itself. Returns what its first changes were."""
    last, energy, spent, share, first, seen, arrays, sweeps = 0.0, kept.low, 0.0, 0.01, 0, 0, name in OWN_NUMBERS, 0
    module.run(spec, n, [], seed, moves_to=1e300, most=1, seconds=30.0)  # built and loaded before the clock starts
    if arrays:
        a_sweep(spec, n, seed, [])
    full = arrays and crowded(n, edges)
    while spent < seconds:
        began = time.process_time()
        if full:
            sweeps += 1
            edges, energy = a_sweep(spec, n, seed * 100_003 + sweeps, edges)
            full, last, spent = crowded(n, edges), math.floor(last) + n, spent + time.process_time() - began
            if kept.tell(spent, energy, last):
                break
            continue
        made = module.run(spec, n, edges, seed, last=last, moves_to=1e300, most=module.LOGGED, seconds=max(0.001, min(share, seconds - spent)), log="arrays" if arrays else True)
        took = time.process_time() - began
        whens, prices = made["arrays"][:2] if "arrays" in made else ([row[0] for row in made["log"]], [row[1] for row in made["log"]])
        count = len(whens)
        if seen < CHECKED and count:
            for when, price in zip(whens[:CHECKED - seen], prices[:CHECKED - seen]):
                first = zlib.crc32(f"{int(when)} {round(float(price), 6)}".encode(), first)
            seen = min(CHECKED, seen + count)
        for place, price in enumerate(prices, 1):
            energy += float(price)
            if energy < kept.low - CLOSE and kept.tell(spent + took * place / count, energy, float(whens[place - 1])):
                return f"{first:08x}" if seen >= CHECKED else ""
        spent, edges, last, share = spent + took, made["edges"], float(made["last"]), min(share * 1.3, max(0.05, seconds / 20))
        kept.tell(spent, energy, last)
        if made["ended"] == "room" and arrays:
            full, edges = True, [(int(a), int(b)) for a, b in edges]
        elif made["ended"] not in ("events", "seconds"):
            break  # nothing can change any more, or it holds no more links
    kept.ended(spent)
    return f"{first:08x}" if seen >= CHECKED else ""


def every_try(name: str, spec: dict, n: int, seed: int, seconds: float, kept: Kept, edges: list) -> str:
    """One engine that makes every try, in stretches that are the same for all of its kind."""
    simulate, spent, stretch, made, pace, first = R.simulate_of(name), 0.0, 0, 0, None, ""
    simulate(spec, n, seed, record_points=2, target_sweeps=1, given_start={"name": "given", "family": "given", "edges": []}, only="given")
    while spent < seconds:
        sweeps = max(1, math.ceil(16 * 1.3 ** stretch))
        left = None if pace is None else int((seconds - spent) / pace)
        if left is not None and left < 1:
            break
        sweeps = sweeps if left is None else min(sweeps, left)
        began = time.process_time()
        found = simulate(spec, n, seed * 100_003 + stretch, record_points=60, target_sweeps=sweeps, given_start={"name": "given", "family": "given", "edges": edges}, only="given")
        took = time.process_time() - began
        [chain] = found["sampling_checkpoint"]["chains"]
        edges = [(int(u), int(v)) for u, v in chain["edge_list"]]
        for row in [*chain["trajectory"], {"move": sweeps * n - 1, "energy": chain["energy"]}]:
            if kept.tell(spent + took * (int(row["move"]) + 1) / (sweeps * n), float(row["energy"]), made + int(row["move"]) + 1):
                return first
        spent, made, pace, stretch = spent + took, made + sweeps * n, took / sweeps, stretch + 1
        if stretch == 1:
            first = f"{zlib.crc32(repr(sorted(tuple(sorted(pair)) for pair in edges)).encode()):08x}"
    kept.ended(spent)
    return first


def as_a_run(law: dict, n: int, seed: int, seconds: float, kept: Kept, start: str) -> str:
    """What the lab makes its runs with, all it does beside the moves counted in; not filmed."""
    from .film import FLOOR
    runner.run({"law": law, "n": n, "seed": seed, "start": start, "sweeps": 256, "until": "gsd"})  # built and loaded before the clock starts
    began = time.process_time()
    FLOOR.heard = lambda move, energy: kept.tell(time.process_time() - began, energy, move + 1)
    try:
        result, _edges = runner.run({"law": law, "n": n, "seed": seed, "start": start, "sweeps": 0, "seconds": seconds}, tell=lambda told: kept.tell(time.process_time() - began, told["energy_a_node"] * n, told["sweeps"] * n))
    finally:
        FLOOR.heard = None
    if result["reached"]:
        kept.tell(result["cpu_run"], result["energy"], result["sweeps"] * n)
    kept.ended(result["cpu_run"])
    kept.moves = result["sweeps"] * n
    return ""


def runners(spec: dict, n: int) -> list[str]:
    """Who can take part, the likely slowest last."""
    skipping = [name for name, module in runner.skipping().items() if n <= module.LARGEST and (module.covers(spec) if module is quiet_moves else module.covers(spec, n))]
    return ["auto", *reversed(skipping), *(name for name in runner.PLAIN if R.ENGINES[name].reference or (R.cpu_runs(name) and R._rust_available(name)))]


def go(name: str, given: dict, n: int, seed: int, seconds: float, start: str = "empty") -> dict:
    """One engine, one seed, one start."""
    law = laws.at_size(given, n)
    spec, floor = laws.spec(law), laws.floor(law, n)
    edges = begins(spec, n, seed, start)
    kept = Kept(float(E.configuration_energy(spec, n, edges)), None if floor is None else floor * n, seconds)
    if name == "auto":
        first = as_a_run(law, n, seed, seconds, kept, start)
    elif name in runner.PLAIN:
        first = every_try(name, spec, n, seed, seconds, kept, edges)
    else:
        module = runner.skipping()[name]
        first = skips(name, module, spec, n, seed, seconds, kept, edges)
        if hasattr(module, "let_go"):
            module.let_go()
    return {"law": law["id"], "n": n, "start": start, "seed": seed, "engine": name, "seconds": seconds, "lowest": floor, "reached": None if kept.reached is None else round(kept.reached, 5), "sweeps": round(kept.moves / n),
            "energy": round(kept.low / n, 6), "first": first, "curve": [(float(f"{at:.4g}"), round(energy / n, 5)) for at, energy in kept.rows]}


def heats(given: dict) -> list[tuple[int, int, str, int]]:
    """(place of the law, size, start, seed): each is run by all engines, one after another, on one core."""
    return [(place, int(n), start, FIRST_SEED + turn) for turn in range(int(given["seeds"])) for n in given["sizes"] for place in range(len(given["laws"])) for start in given["starts"]]


def longest(given: dict, cores: int) -> float:
    """Seconds the race can take at most: every engine using all its time."""
    engines = [len(runners(laws.spec(laws.at_size(law, n)), n)) for law in given["laws"] for n in given["sizes"]]
    cores = max(1, min(int(cores), len(engines) * len(given["starts"]) * int(given["seeds"])))
    whole = sum(engines) * len(given["starts"]) * int(given["seeds"]) * float(given["seconds"])
    return max(whole / cores, max(engines, default=0) * float(given["seconds"]))


def child(asked: str, waiting, told, core: int | None = None) -> None:
    """One core of the race, a process of its own: it takes heats as they come, and tells a row for every engine that ends."""
    given = json.loads(asked)
    if core is not None and hasattr(os, "sched_setaffinity"):
        try:
            os.sched_setaffinity(0, {core})  # all engines of a heat on the same core, since a processor's cores need not be alike
        except OSError:
            pass
    while True:
        try:
            place, n, start, seed = waiting.get(timeout=0.5)
        except queue.Empty:
            break
        law = given["laws"][place]
        try:
            names = runners(laws.spec(laws.at_size(law, n)), n)
        except (ValueError, ArithmeticError) as failed:
            told.put(("row", {"law": law["id"], "n": n, "start": start, "seed": seed, "engine": "auto", "error": str(failed)[:200]}))
            continue
        for name in names:
            try:
                told.put(("row", go(name, law, n, seed, float(given["seconds"]), start)))
            except (RuntimeError, ArithmeticError, ValueError, OSError, KeyError) as failed:
                told.put(("row", {"law": law["id"], "n": n, "start": start, "seed": seed, "engine": name, "error": f"{type(failed).__name__}: {failed}"[:200]}))
    told.put(("end", None))


def begin(asked: dict, cores: int, context=multiprocessing) -> dict:
    """The processes of a race and the queue they tell their rows through."""
    waiting, told, all_heats = context.Queue(), context.Queue(), heats(asked)
    for heat in all_heats:
        waiting.put(heat)
    own = sorted(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else []
    processes = [context.Process(target=child, args=(json.dumps(asked), waiting, told, own[at] if at < len(own) else None), daemon=True) for at in range(max(1, min(int(cores), len(all_heats))))]
    for process in processes:
        process.start()
    return {"processes": processes, "waiting": waiting, "told": told, "left": len(processes)}  # `waiting` is held on to: the processes find it by name when they start


if __name__ == "__main__":
    wanted = [law for law in laws.BUILT_IN if law["id"] in (sys.argv[1] if len(sys.argv) > 1 else "d4n").split(",")]
    size, allowed, seeds = ([int(n) for n in (sys.argv[2] if len(sys.argv) > 2 else "64").split(",")], float(sys.argv[3]) if len(sys.argv) > 3 else 30.0, int(sys.argv[4]) if len(sys.argv) > 4 else 3)
    for place, n, start, seed in heats({"laws": wanted, "sizes": size, "seeds": seeds, "starts": STARTS}):
        for name in runners(laws.spec(laws.at_size(wanted[place], n)), n):
            row = go(name, wanted[place], n, seed, allowed, start)
            print(json.dumps({key: value for key, value in row.items() if key != "curve"}), flush=True)
