from __future__ import annotations

import math
import os
import time

import numpy as np

from graph_scale_dynamics.engine import engine as E
from graph_scale_dynamics.observability.course import KINDS
from graph_scale_dynamics.research import babe_draws as D
from graph_scale_dynamics.research import babe_moves as B
from graph_scale_dynamics.services.worker import quiet_phase as P

LEAST, LARGEST = 256, B.LARGEST
DRAWS_A_CHANGE, WEIGHED_AGAIN = 5000, 2048
AT_A_TIME, SECONDS_AT_A_TIME = 1 << 16, 2.0
BY, BY_DRAWS, BY_LISTS = "by", "draws", "lists"
STEP = np.array([1 if name.startswith("added") else -1 if name.startswith("deleted") else 0 for name in D.KINDS])
OF_KIND = np.array([0 if name.startswith("added") else 1 if name.startswith("deleted") else 2 for name in D.KINDS])
SAID = (f"for graphs of {LEAST} to {LARGEST:,} nodes, a run of a law the babe engines cover is made without its refused moves from its first look on, whatever they cost. At each look it is told which engine goes on: the one that draws its moves with random numbers "
        f"of its own (research/babe_draws.py) while it draws no more than {DRAWS_A_CHANGE:,} moves for each it takes, else the one that weighs every change (research/babe_moves.py), which is dearer a change and never draws in vain; that one's graph is weighed again after every {WEIGHED_AGAIN:,} changes, and goes over to the first at once where it pays. Both take every move at the study's engine's own chance")


def covers(spec: dict, n: int) -> bool:
    return LEAST <= int(n) <= LARGEST and B.covers(spec, n) and D.covers(spec, n)


def goes_on_by(spec: dict, n: int, edges) -> str:
    bound = D.run(spec, n, edges, 0, moves_to=0.0, most=1)
    if bound["ended"] == "room":
        return BY_LISTS
    return BY_DRAWS if bound["most_chance"] <= DRAWS_A_CHANGE * B.chance(spec, n, edges) else BY_LISTS


class Since:
    def __init__(self):
        self.changes, self.kinds, self.signs, self.prices, self.last_decrease = 0, np.zeros(3, dtype=np.int64), {}, {}, None

    def add(self, kinds: np.ndarray, prices: np.ndarray, whens: np.ndarray) -> None:
        if not len(kinds):
            return
        of = OF_KIND[kinds]
        self.changes += len(kinds)
        self.kinds += np.bincount(of, minlength=3)
        for (kind, sign), count in zip(*((one.tolist() if at else [tuple(row) for row in one.tolist()]) for at, one in enumerate(np.unique(np.stack([of, np.sign(prices).astype(np.int64)], 1), axis=0, return_counts=True))), strict=True):
            self.signs[(kind, sign)] = self.signs.get((kind, sign), 0) + count
        for price, count in zip(*(one.tolist() for one in np.unique(prices, return_counts=True)), strict=True):
            name = E.delta_h_bin(price)
            self.prices[name] = self.prices.get(name, 0) + count
        falls = np.flatnonzero(prices < 0)
        if len(falls):
            self.last_decrease = int(whens[falls[-1]]) - 1

    def take(self, other: Since) -> None:
        self.changes += other.changes
        self.kinds += other.kinds
        for mine, theirs in ((self.signs, other.signs), (self.prices, other.prices)):
            for name, count in theirs.items():
                mine[name] = mine.get(name, 0) + count
        self.last_decrease = self.last_decrease if other.last_decrease is None else other.last_decrease

    def counted(self, part: dict, shares: dict, look: int, at: int, done: int) -> None:
        now, was = P.tries_of(shares, done - look), P.tries_of(shares, at - look)
        for (kind, sign), count in sorted(self.signs.items()):
            part["counts"][f"{KINDS[kind]}.global.{'neg' if sign < 0 else 'pos' if sign > 0 else 'zero'}.accepted"] += count
        for at_, name in enumerate(("add", "delete", "made")):
            part["counts"][f"{KINDS[at_]}.global.pos.rejected"] += now[name] - was[name] - int(self.kinds[at_])
        for side in ("proposed", "accepted"):
            for name, count in sorted(self.prices.items()):
                part["delta_h_log2"][side][name] = part["delta_h_log2"][side].get(name, 0) + count
        if self.last_decrease is not None:
            part["last_decrease_move"] = self.last_decrease
        part["parts"]["moves"] += done - at


def pairs(edges) -> list[tuple[int, int]]:
    return [(a, b) if a < b else (b, a) for a, b in np.asarray(edges).reshape(-1, 2).tolist()]


def stretch(phase, part: dict, stands: dict, *, ctx, rng, held, from_, at, to, points, stop_file, enforce_limits, arm, work_room=None, work_weights=None):
    n, spec, key = int(ctx.n), ctx.candidate_spec, P.key_of(rng)
    course, clock = P.Course(ctx, phase.runner, held["trajectory"], stop_file), time.process_time()
    energy, last, peak = held["energy"], int(stands["last"]), held["peak"]
    cap = math.floor(float(ctx.mean_degree_cap) * n / 2.0) if enforce_limits and ctx.mean_degree_cap is not None else None
    listed = pairs(held["state"].edge_list)
    edges = np.array(listed, dtype=np.int32).reshape(-1, 2)
    reference = set(listed) if arm is not None else None if held["late_change"] is None else (
        set(listed) - {tuple(pair) for pair in held["late_change"]["added"]} | {tuple(pair) for pair in held["late_change"]["removed"]})
    late_from = arm if arm is not None else (held["late_change"] or {}).get("from_move")
    every, first = max(1, (to - from_) // max(1, points)), P.tries_of(stands["shares"], at - stands["look"])
    base = [E._counter(held[side]) for side in ("attempted", "proposed", "accepted")]
    whole, since = Since(), Since()
    kept = {"move": at - 1, "edges": listed, "energy": energy, "peak": peak, "last": last}
    before, ended = None, None

    def counts(done: int) -> tuple:
        now, was = P.asked_and_made(P.tries_of(stands["shares"], done - stands["look"])), P.asked_and_made(first)
        return (*({kind: base[side][kind] + now[side][kind] - was[side][kind] for kind in KINDS} for side in (0, 1)), {kind: base[2][kind] + int(whole.kinds[place]) for place, kind in enumerate(KINDS)})

    def recorded(move: int) -> None:
        nonlocal before, since, edges
        moved = since.changes > 0
        whole.take(since)
        listed = pairs(edges) if moved else kept["edges"]
        edges = np.array(listed, dtype=np.int32).reshape(-1, 2) if moved else edges
        before = dict(course.point(move, listed, energy, counts(move + 1), None if moved else before), **{P.SINCE: stands["since"]})
        course.trajectory.append(before)
        kept.update(move=move, edges=listed, energy=energy, peak=peak, last=last)
        since = Since()

    def spent(move: int) -> int:
        return held["spent"] + int(work_weights[0]) * (move + 1 - at)

    mark = min(from_ + every * (-(-(at - from_) // every)), to - 1)
    while ended is None and mark < to:
        if stop_file is not None and os.path.exists(stop_file):
            ended = {"reason": "stop_requested", "at_move": kept["move"]}
            break
        begun = time.process_time()
        made = D.run(spec, n, edges, key, moves_to=float(mark + 1), last=float(last), most=AT_A_TIME, most_edges=cap, seconds=SECONDS_AT_A_TIME, stop_file=stop_file, log="arrays")
        whens, prices, kinds = made["arrays"]
        P.SPENT.add(P.made_with(made["contract"]), changes=made["events"], changing_seconds=time.process_time() - begun)
        if made["events"]:
            peak = max(peak, len(edges) + int(np.cumsum(STEP[kinds]).max()))
            since.add(kinds, prices, whens)
            edges, energy, last = made["edges"], energy + made["energy_change"], int(made["last"])
        if made["ended"] in ("target", "at_rest"):
            recorded(mark)
            if work_room is not None and mark < to - 1 and spent(mark) >= int(work_room):
                ended = {"reason": "work_budget", "at_move": mark, "units": spent(mark)}
            mark = min(from_ + every * ((mark - from_) // every + 1), to - 1) if mark < to - 1 else to
        elif made["ended"] == "mean_degree_cap":
            recorded(last - 1)
            ended = {"reason": "mean_degree_cap", "at_move": last - 1, "at_sweep": (last - 1) // max(1, n), "mean_degree_at_stop": 2.0 * len(edges) / n, "cap": float(ctx.mean_degree_cap), "trajectory_points": len(course.trajectory)}
        elif made["ended"] == "stopped":
            ended = {"reason": "stop_requested", "at_move": kept["move"]}
        elif made["ended"] == "room":
            break
    done = kept["move"] + 1
    attempted, proposed, accepted = counts(done)
    held["spent"] = held["spent"] if work_room is None else spent(kept["move"])
    whole.counted(part, stands["shares"], stands["look"], at, done)
    now = set(kept["edges"])
    P.SPENT.went(P.NAMES[D.CONTRACT], n, at, done, whole.changes, time.process_time() - clock)
    held.update(state=course.state(kept["edges"], held["state"]), energy=kept["energy"], attempted=attempted, proposed=proposed, accepted=accepted, peak=kept["peak"],
                late_change=None if reference is None else {"contract": E.LATE_CHANGE_CONTRACT, "from_move": int(late_from), "added": sorted(now - reference), "removed": sorted(reference - now)})
    return ended, dict(stands, at=done, last=kept["last"]), ended is None and done < to


__all__ = ["AT_A_TIME", "BY", "BY_DRAWS", "BY_LISTS", "DRAWS_A_CHANGE", "LARGEST", "LEAST", "SAID", "Since", "WEIGHED_AGAIN", "covers", "goes_on_by", "pairs", "stretch"]
