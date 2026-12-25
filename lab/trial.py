"""One trial: a law, a plan for its temperature, a start and a seed, until a perfect sheet stands. What the Optimizations page is made of.

A trial is not a run of the Compare page. It uses GSD's engines without refused moves directly, from the first move on, and it looks at every
single change. So it knows to the move when the first perfect sheet stood: every node with four links, every link in exactly two squares, each
piece a torus or a Klein bottle by GSD's own sheet reader.

Which engine: where squares and overlap weigh 6 to 1 (only their ratio to each other and to the temperature counts) research/babe_draws.py, as
long as it draws few moves in vain for each it makes; then, above 64 nodes and from beta 3.75 up, research/babe_moves.py; else
research/sheet_moves.py, or on a processor without AVX-512 research/quiet_moves.py. All of them make every move at the same chance a try. The choice hangs on counts, never on time, so a seed always gives the same trial.
GSD itself uses the first only from beta 3.75 up. It is as exact below that: tools/check_draws.py compares the chance of every move with the quiet
engine's, down to beta 1.

A temperature plan is a staircase of short stretches at a fixed temperature, each an ordinary call of the engine from the graph the last one left.
"""
from __future__ import annotations

import ctypes
import hashlib
import math
import os
import time

import numpy as np

from . import laws
from graph_scale_dynamics.engine import engine as E
from graph_scale_dynamics.measurements import random_starts
from graph_scale_dynamics.research import babe_draws as D
from graph_scale_dynamics.research import babe_moves as B
from graph_scale_dynamics.research import closed_sheets
from graph_scale_dynamics.research import quiet_moves as Q
from graph_scale_dynamics.research import sheet_moves as S

STEPS_A_COOLING = 24  # temperatures on the way from hot to cold
AT_A_TIME, AT_A_TIME_COLD, AT_A_TIME_LARGE = 4096, 256, 2048  # changes in one call of the engine
IN_VAIN, IN_VAIN_BABE, IN_VAIN_LARGE = {64: 350, 128: 1500, 256: 5000}, 1500, 3500  # draws for one change, from which on weighing every move is quicker; the last one above 256 nodes
A_CHANGE = 60  # what a change costs the draws engine besides, in draws
SAME = 1e-6
STARTS = ("empty", "random")
RANDOM_DEGREE = 3.637129  # of the random start: the one GSD drew for this law (policies.json)


def as_babe(law: dict) -> dict | None:
    """The same law told in units of its overlap, where the draws engine takes it: squares 6, overlap 1, a whole number for the degree."""
    unit = float(law["overlap"])
    if unit <= 0 or abs(float(law["square"]) / unit - 6.0) > 1e-9:
        return None
    anchor = float(law["anchor"]) / unit
    return None if anchor > 200 or abs(anchor - round(anchor)) > 1e-9 else {**law, "anchor": float(round(anchor)), "square": 6.0, "overlap": 1.0}


class Engine:
    """One law at one size, at any temperature: `go` makes its next changes and gives them as arrays (moves at which they were made, prices, what changed)."""

    def __init__(self, law: dict, n: int):
        self.n, self.unit, self.law, self.given, self.drawing, self.bound = n, 1.0, law, None, False, None
        self.lists = S if S.covers(laws.spec({**law, "beta": 4.0}), n) else Q
        self.told = self.spec = None
        self.scaled, self.work = None, 0.0  # work: the cost so far in draws, the same on every machine (some 0.05 to 0.1 microseconds each)
        scaled = as_babe(law) if D.covers(laws.spec({**laws.BUILT_IN[1], "beta": 4.0}), n) else None
        if scaled is not None:
            self.unit, self.scaled, self.given, self.drawing = float(law["overlap"]), scaled, D._given(laws.spec({**scaled, "beta": 4.0}), n, []), True
        self.most_in_vain = self._most(4.0)

    def _by_babe(self, beta: float) -> bool:
        return self.scaled is not None and self.n > 64 and beta * self.unit >= 3.75

    def _most(self, beta: float) -> int:
        return (IN_VAIN_BABE if self.n <= 256 else IN_VAIN_LARGE) if self._by_babe(beta) else next((most for size, most in IN_VAIN.items() if self.n <= size), 5000)

    def at(self, beta: float) -> None:
        """A new temperature. The engine that was the better one just before goes on."""
        self.most_in_vain = self._most(beta)

    def go(self, beta: float, edges: np.ndarray, key: int, *, last: float, to: float):
        """(arrays, edges, move of the last change, did it get to `to`?)"""
        return self._draw(beta, edges, key, last, to) if self.drawing else self._weigh(beta, edges, key, last, to)

    def _weigh(self, beta, edges, key, last, to):
        most = AT_A_TIME if self.given is None else AT_A_TIME_COLD if self.n <= 256 else AT_A_TIME_LARGE
        babe, least = self._by_babe(beta), 20.0 * self.n
        if self.told != (babe, beta):
            self.told, self.spec = (babe, beta), laws.spec({**self.scaled, "beta": beta * self.unit} if babe else {**self.law, "beta": beta})
        lists, spec, unit = (B, self.spec, self.unit) if babe else (self.lists, self.spec, 1.0)
        got = lists.run(spec, self.n, edges.tolist(), key, moves_to=to, last=last, most=most, log=True)
        log, count = got["log"], got["events"]
        self.work += least + count * self._most(beta)
        if self.bound is not None and self.bound < 0.5 * self.most_in_vain * got["chance_left"]:
            self.drawing = True
        when = np.fromiter((row[0] for row in log), float, count)
        return (when, np.fromiter((row[1] for row in log), float, count) * unit, np.array([row[2] for row in log], dtype=np.int32).reshape(-1, 5)), np.array(got["edges"], dtype=np.int32).reshape(-1, 2), got["last"], got["ended"] in ("target", "at_rest")

    def _draw(self, beta, edges, key, last, to):
        n, given, most = self.n, list(self.given), AT_A_TIME_COLD if self.n <= 64 else AT_A_TIME
        given[1], given[2], given[5] = len(edges), np.ascontiguousarray(edges, dtype=np.int32).reshape(-1) if len(edges) else np.zeros(2, dtype=np.int32), float(beta) * self.unit
        room, asked, seen = min(n * (n - 1) // 2, n * D.FULLEST // 2), np.zeros(1), np.full(2, np.nan)
        out, kinds, ways = np.empty(8 * n + 16, dtype=np.int32), np.zeros(len(D.KINDS), dtype=np.int64), np.zeros(2 * len(D.WAYS), dtype=np.int64)
        count, why, events, at, change, bound = ctypes.c_int(), ctypes.c_int(), ctypes.c_int64(), ctypes.c_double(float(last)), ctypes.c_double(), ctypes.c_double()
        who, what = np.zeros(5 * most + 5, dtype=np.int32), np.zeros(2 * most + 2)
        if self.bound:  # not further than where eight changes would have come if drawing still pays
            to, whole = min(to, float(last) + 8.0 * self.most_in_vain / self.bound), to
        else:
            whole = to
        library = D._library()
        library.gsd_draws_one_by_one(0)
        library.gsd_draws_run(*given, key & (1 << 64) - 1, 0, float(to), most, room, 1e18, None, 0, asked, seen, who.ctypes.data, what.ctypes.data, out, *(ctypes.byref(one) for one in (count, at, change, events, bound)), kinds, ways, ctypes.byref(why))
        made, ended = events.value, D.ENDED[why.value] if why.value >= 0 else "wrong"
        self.bound, drawn = bound.value, int(ways[:len(D.WAYS)].sum())
        self.work += 20.0 * n + drawn + A_CHANGE * made
        if ended not in ("target", "at_rest", "events"):  # a node with more than eight links, or more links than this engine holds: the lists take over
            self.drawing, self.bound = False, 0.0  # for a moment: after the next changes it is tried again
            if not made:
                return self._weigh(beta, edges, key, last, to)
        elif drawn > self.most_in_vain * max(1, made):
            self.drawing = False
        return (what[:2 * made:2].copy(), what[1:2 * made:2] * self.unit, who[:5 * made].reshape(-1, 5).copy()), out[:2 * count.value].reshape(-1, 2).copy(), to if ended == "target" else at.value, ended == "at_rest" or ended == "target" and to >= whole


def links_of_the_start(start: str, n: int, seed: int) -> list[tuple[int, int]]:
    return [] if start == "empty" else [(int(a), int(b)) for a, b in random_starts.build(n, RANDOM_DEGREE, seed)]


def key_of(seed: int, n: int, start: str) -> int:
    return int.from_bytes(hashlib.sha256(f"trial/{start}/{n}/{seed}".encode()).digest()[:8], "little")


# ---- the temperature

def beta_at(plan: dict, share: float) -> float:
    """Between hot (share 0) and cold (share 1); `hot` may be the colder one, and then it is warmed. 'temperature': T falls evenly. 'beta': 1/T rises evenly. 'log': T falls by the same factor in equal times."""
    hot, cold, shape = float(plan["hot"]), float(plan["cold"]), plan.get("shape", "log")
    if shape == "temperature":
        return 1.0 / (1.0 / hot + (1.0 / cold - 1.0 / hot) * share)
    if shape == "beta":
        return hot + (cold - hot) * share
    return hot * (cold / hot) ** share


def stairs(plan: dict | None, beta: float):
    """(sweeps at which a stretch ends, its beta, sweeps at which the cooling it belongs to ends), without end.
    None or {"kind": "fixed"}: one temperature.
    "cool": from hot to cold in `over` sweeps, then cold for good.
    "again": the same over and over, each time `grow` times as long."""
    if not plan or plan.get("kind", "fixed") == "fixed":
        yield math.inf, beta, 0.0
        return
    over, begun = float(plan["over"]), 0.0
    while True:
        for step in range(STEPS_A_COOLING):
            yield begun + over * (step + 1) / STEPS_A_COOLING, beta_at(plan, (step + 0.5) / STEPS_A_COOLING), begun + over
        begun, over = begun + over, over * float(plan.get("grow", 1.0))
        if plan["kind"] == "cool":
            yield math.inf, float(plan["cold"]), begun
            return


# ---- is it a sheet?

def changed(links: set, who) -> None:
    kind, a, b, c, d = who
    name = Q.KINDS[kind]
    if name == "swapped":
        links.difference_update(((a, b) if a < b else (b, a), (c, d) if c < d else (d, c)))
        links.update(((a, c) if a < c else (c, a), (b, d) if b < d else (d, b)))
    elif name.startswith("added"):
        links.add((a, b) if a < b else (b, a))
    else:
        links.discard((a, b) if a < b else (b, a))


def sheet_name(n: int, links) -> str | None:
    """'torus', 'Klein bottle', '2 tori', 'Klein bottle + torus' ... where every piece is a closed flat sheet; else None."""
    if len(links) != 2 * n:
        return None
    degree = [0] * n
    for a, b in links:
        degree[a] += 1
        degree[b] += 1
    if any(d != 4 for d in degree):
        return None
    found = closed_sheets.ending(n, links)
    if not found.get("closed"):
        return None
    names: dict[str, int] = {}
    for one in closed_sheets.pieces(n, links):
        names[one["sheet"]["name"]] = names.get(one["sheet"]["name"], 0) + 1
    many = {"torus": "tori", "Klein bottle": "Klein bottles"}
    return " + ".join(name if count == 1 else f"{count} {many.get(name, name)}" for name, count in sorted(names.items()))


def sheet_energy(law: dict, n: int) -> float:
    """A perfect sheet has one square a node and two links a node, each in two squares."""
    return n * (float(law["anchor"]) * (4 - int(law["k"])) ** 2 - float(law["square"]) + 2.0 * float(law["overlap"]))


# ---- the trial

def trial(law: dict, n: int, start: str, seed: int, plan: dict | None = None, *, sweeps: float, work: float, stop_file=None, curve: bool = False, state: dict | None = None) -> dict:
    """Until the first perfect sheet stands, to the move, or until `sweeps` or `work` (Engine.work) are used up. Where the stop file appears it gives back a state;
    a trial that goes on from it is the trial that was not stopped: the engines' random numbers hang on the seed and the move alone."""
    began, before = time.process_time(), float((state or {}).get("cpu") or 0.0)
    engine, key, want = Engine(law, n), key_of(seed, n, start), sheet_energy(law, n)
    if state is None:
        links = {(a, b) if a < b else (b, a) for a, b in links_of_the_start(start, n, seed)}
        edges, energy = np.array(sorted(links), dtype=np.int32).reshape(-1, 2), E.configuration_energy(laws.spec({**law, "beta": 4.0}), n, sorted(links))
        last, made, tried, path, marks = 0.0, 0, 0, [(0.0, energy / n)], 1.0
    else:
        edges, energy = np.array(state["edges"], dtype=np.int32).reshape(-1, 2), state["energy"]
        last, made, tried, path, marks = state["last"], state["made"], state["tried"], [tuple(row) for row in state["path"]], state["marks"]
        engine.work, engine.drawing, engine.bound = state["work"], state["drawing"], state["bound"]
    hit, end, why = None, float(sweeps) * n, "sweeps"

    def spent() -> float:
        return round(before + time.process_time() - began, 4)
    for until, beta, _cooled in stairs(plan, float(law.get("beta") or 0.0)):
        stop = min(until * n, end)
        if last >= stop and stop < end:
            continue  # a stretch that lies behind a trial that goes on
        engine.at(beta)
        while last < stop and hit is None:
            if stop_file is not None and os.path.exists(stop_file):
                return {"stopped": True, "state": {"edges": edges.tolist(), "energy": energy, "last": last, "made": made, "tried": tried, "path": path, "marks": marks, "work": engine.work, "drawing": engine.drawing, "bound": engine.bound, "cpu": spent()}}
            (whens, prices, who), edges_now, at_now, done = engine.go(beta, edges, key, last=last, to=stop)
            if len(whens):
                levels = energy + np.cumsum(prices)
                there = np.abs(levels - want) < SAME * max(1.0, abs(want))
                if there.any() and tried < 400:
                    held, read = {(a, b) if a < b else (b, a) for a, b in edges.tolist()}, 0
                    for place in np.flatnonzero(there).tolist():
                        for row in who[read:place + 1].tolist():
                            changed(held, row)
                        read = place + 1
                        tried += 1
                        name = sheet_name(n, held)
                        if name is not None:
                            hit = {"sweeps": float(whens[place]) / n, "changes": made + place + 1, "shape": name, "cpu": spent(), "beta": beta}
                            break
                if curve:
                    while whens[-1] / n >= marks and (hit is None or marks <= hit["sweeps"]):
                        place = int(np.searchsorted(whens, marks * n, side="right"))
                        path.append((round(marks, 2), round(float(levels[place - 1] if place else energy) / n, 5)))
                        marks *= 10 ** 0.1
                energy = float(levels[-1])
                made += len(whens)
            edges = edges_now
            last = stop if done else float(at_now)  # where nothing more happens in a stretch, the next one draws anew from its beginning
            if engine.work >= work and hit is None:
                why = "work"
                break
        if hit is not None or last >= end or why == "work":
            break
    out = {"ended": why, "sweeps": max(1.0, end if why == "sweeps" else last) / n, "changes": made, "work": round(engine.work), "cpu": spent(), "energy_a_node": round(energy / n, 5), "above": round((energy - want) / n, 5), "links": len(edges), "shape": None}
    if hit is not None:
        out.update(ended="sheet", sweeps=hit["sweeps"], changes=hit["changes"], energy_a_node=round(want / n, 5), above=0.0, links=2 * n, shape=hit["shape"], hit=hit)
    if curve:
        out["curve"] = path
    return out


def finished_sheet(n: int) -> list[tuple[int, int]]:
    """The square torus of n nodes."""
    side = math.isqrt(n)
    if side * side != n or side < 5:
        raise ValueError("a square torus needs a square number of nodes, 25 at least")
    at = lambda x, y: (x % side) * side + y % side  # noqa: E731
    return sorted({(min(a, b), max(a, b)) for x in range(side) for y in range(side) for a, b in ((at(x, y), at(x + 1, y)), (at(x, y), at(x, y + 1)))})


def lasting(law: dict, n: int, seed: int, *, sweeps: float, work: float, stop_file=None) -> dict:
    """The other way round: a finished torus, left to this law for a while. "stood" is the share of that time in which it was perfect. It tells a setting at which sheets melt from one at which they last but do not get finished."""
    began, energy, want, key = time.process_time(), sheet_energy(law, n), sheet_energy(law, n), key_of(seed, n, "sheet")
    engine, edges, last, made, end, stood = Engine(law, n), np.array(finished_sheet(n), dtype=np.int32), 0.0, 0, float(sweeps) * n, 0.0
    engine.at(float(law["beta"]))
    while last < end and engine.work < work:
        if stop_file is not None and os.path.exists(stop_file):
            return {"stopped": True}
        (whens, prices, _who), edges, at, done = engine.go(float(law["beta"]), edges, key, last=last, to=end)
        levels = np.concatenate(([energy], energy + np.cumsum(prices)))
        moments = np.concatenate(([last], whens, [end if done else at]))
        stood += float(np.sum(np.diff(moments)[np.abs(levels - want) < SAME * max(1.0, abs(want))]))
        energy, last, made = float(levels[-1]), end if done else float(at), made + len(whens)
    return {"ended": "sweeps" if last >= end else "work", "sweeps": last / n, "changes": made, "work": round(engine.work), "cpu": round(time.process_time() - began, 4), "above": round((energy - want) / n, 5), "stood": round(stood / max(1.0, last), 4)}
