from __future__ import annotations

import math
import os
import time

import numpy as np

from graph_scale_dynamics.engine import engine as E
from graph_scale_dynamics.observability.course import KINDS
from graph_scale_dynamics.research import babe_course as C
from graph_scale_dynamics.research import babe_draws as D
from graph_scale_dynamics.research import babe_late as L
from graph_scale_dynamics.research import babe_moves as B
from graph_scale_dynamics.services.worker import drawn_stretches as W
from graph_scale_dynamics.services.worker import quiet_engines
from graph_scale_dynamics.services.worker import quiet_phase as P

CONTRACT, SETTLED = "gsd-quiet-phase-4", "gsd-quiet-phase-5"
EARLY = (0, 8, 32, 128, 512)
WORTH, WORTH_ABOVE, WORTH_AT = ((64, 350), (128, 1000), (256, 3000)), 5000, 1024
ENOUGH_SEEN, SURELY = 64, 2.0
LISTED_AGAIN, DRAWN_AGAIN_A_NODE = 2048, 8
SECONDS_AT_A_TIME = 2.0
BY, DRAWS, LISTS = "by", "draws", "lists"
SAID = (f"a run of a law the babe engines cover is made without its refused moves from its first move on, at every size to {D.LARGEST:,} nodes, by the engine that draws its moves (research/babe_draws.py). To {B.LARGEST:,} nodes it is told at each look, and after a number of "
        f"changes fixed beforehand, whether that engine draws so many moves for each it takes that weighing every change is cheaper ({', '.join(f'{draws:,} to {n} nodes' for n, draws in WORTH)}, {WORTH_ABOVE:,} to {WORTH_AT:,} and more with the root of the size above): then the engines "
        f"that weigh every change go on (services/worker/quiet_engines.py). A graph with a node of more than {D.FULLEST} links is made by the study's engine until the next look; looks stand at {', '.join(str(sweeps) for sweeps in EARLY)} sweeps and where those of {P.SOONER} do. "
        f"A run's points are counted from its changes (research/babe_course.py) and say what they said. Every other law is made as {P.SOONER} makes it. {SETTLED} is the same with the engine that draws a settled graph's moves another way (research/babe_late.py) in the first one's place, "
        f"on a processor that has its instructions ({L.NEEDS[-1]} is the one the first does not ask for); a draw of it counts as {L.DEAR:g} where it is weighed against the lists")


def covers(spec: dict, n: int) -> bool:
    return D.covers(spec, n) and C.covers(spec)


def drawing(contract: str, spec: dict, n: int):
    return L if contract == SETTLED and L.covers(spec, n) else D


def reaches(ctx) -> bool:
    return not float(ctx.proposal_locality or 0.0) and getattr(ctx, "cooling_moves", None) is None and not getattr(ctx, "local_walk", False) and covers(ctx.candidate_spec, int(ctx.n))


def looks(n: int, begin: int, end: int) -> list[int]:
    return [at for sweeps in EARLY if begin <= (at := sweeps * int(n)) < end] + P.looks(n, begin, end)


def worth(n: int) -> float:
    return next((float(draws) for most, draws in WORTH if int(n) <= most), WORTH_ABOVE * max(1.0, math.sqrt(int(n) / WORTH_AT)))


def goes_on_by(spec: dict, n: int, edges: np.ndarray, most_links: int, *, bound: float | None = None, changes: int = 0, moves: int = 0, engine=D) -> str | None:
    if most_links <= D.FULLEST and bound is None:
        asked = engine.run(spec, n, edges, 0, moves_to=0.0, most=1, known=True)
        bound = None if asked["ended"] == "room" else asked.get("dear", asked["most_chance"])
    if most_links > D.FULLEST or bound is None:
        if int(n) > B.LARGEST or most_links >= C.most_links(n) - 1:
            return None
        tries = P.worth_a_change(spec, n, len(edges), P.SOONER)
        chance, _by = quiet_engines.chance(spec, n, W.pairs(edges), enough=tries)
        return LISTS if P.is_quiet(chance, tries) else None
    if int(n) > B.LARGEST:
        return DRAWS
    if changes >= ENOUGH_SEEN:
        a_change = bound * moves / changes
        if a_change * SURELY <= worth(n):
            return DRAWS
        if a_change >= SURELY * worth(n):
            return LISTS
    return DRAWS if bound <= worth(n) * quiet_engines.chance(spec, n, W.pairs(edges), enough=math.inf)[0] else LISTS


def can_move(spec: dict, n: int, edges) -> bool:
    if int(n) <= B.LARGEST:
        return quiet_engines.chance(spec, n, edges, enough=math.inf)[0] > 0
    return D.run(spec, n, edges, 0, moves_to=float(P.LONGEST_DRAWN), most=1)["ended"] != "at_rest"


def in_order(edges: np.ndarray) -> np.ndarray:
    listed = np.sort(np.asarray(edges, dtype=np.int32).reshape(-1, 2), axis=1)
    return np.ascontiguousarray(listed[np.lexsort((listed[:, 1], listed[:, 0]))])


def after(edges: np.ndarray, who: np.ndarray) -> np.ndarray:
    held = P.Edges(0, W.pairs(edges))
    for kind, a, b, c, d in who.tolist():
        held.change(D.KINDS[kind], a, b, c, d)
    return np.array(held.listed, dtype=np.int32).reshape(-1, 2)


def made_by(by: str, spec: dict, n: int, edges: np.ndarray, key: int, *, goal: int, last: int, most: int, cap: int | None, stop_file=None, seconds: float = SECONDS_AT_A_TIME, engine=D) -> dict:
    begun = time.process_time()
    given = {"moves_to": float(goal), "last": float(last), "most_edges": cap, "stop_file": stop_file}
    if by == DRAWS:
        made = engine.run(spec, n, edges, key, most=most, seconds=seconds, log="arrays", known=True, **given)
        whens, prices, kinds = made["arrays"]
        out = {"when": whens, "price": prices, "kind": kinds, "who": made["who"], "edges": made["edges"], "bound": made.get("dear", made["most_chance"])}
    else:
        made = quiet_engines.run(spec, n, W.pairs(edges), key, most=min(most, P.AT_A_TIME), seconds=seconds, log=True, **given)
        who = np.array([change[2] for change in made["log"]], dtype=np.int32).reshape(-1, 5)
        out = {"when": np.array([change[0] for change in made["log"]], dtype=np.float64), "price": np.array([change[1] for change in made["log"]], dtype=np.float64), "kind": who[:, 0], "who": who,
               "edges": np.array(made["edges"], dtype=np.int32).reshape(-1, 2), "bound": None}
    P.SPENT.add(P.made_with(made["contract"]), changes=len(out["when"]), changing_seconds=time.process_time() - begun)
    return {**out, "by": P.NAMES.get(made["contract"], made["contract"]), "ended": made["ended"], "last": int(made["last"]) if len(out["when"]) else int(last)}


def marks_of(from_: int, at: int, to: int, points: int) -> np.ndarray:
    every = max(1, (to - from_) // max(1, points))
    first = from_ + every * (-(-(at - from_) // every))
    return np.append(np.arange(first, to - 1, every, dtype=np.int64), np.int64(to - 1))


class Since(W.Since):
    def add(self, kinds: np.ndarray, prices: np.ndarray, whens: np.ndarray) -> None:
        if not len(kinds):
            return
        whole = prices.astype(np.int64)
        least, of = int(whole.min()), W.OF_KIND[kinds]
        wide = int(whole.max()) - least + 1
        counted = np.bincount(of * wide + whole - least, minlength=3 * wide).reshape(3, wide)
        self.changes += len(kinds)
        self.kinds += counted.sum(1)
        for kind, place in np.argwhere(counted).tolist():
            count, price = int(counted[kind, place]), float(place + least)
            for held, name in ((self.signs, (kind, int(np.sign(price)))), (self.prices, E.delta_h_bin(price))):
                held[name] = held.get(name, 0) + count
        falls = np.flatnonzero(whole < 0)
        if len(falls):
            self.last_decrease = int(whens[falls[-1]]) - 1


def went(pieces: list[dict], n: int, done: int, lost: int) -> None:
    for piece in reversed(pieces):
        gone = min(lost, piece["changes"])
        piece["changes"] -= gone
        lost -= gone
    for piece, until in zip(pieces, [*(after["at"] for after in pieces[1:]), done][:len(pieces)], strict=True):
        P.SPENT.went(piece["by"], n, min(piece["at"], done), min(until, done), piece["changes"], piece["seconds"])


class Held(dict):
    def edges_now(self) -> np.ndarray:
        if self.get("edges") is None:
            self["edges"] = np.array(self["state"].edge_list, dtype=np.int32).reshape(-1, 2)
        return self["edges"]

    def now(self, edges: np.ndarray) -> None:
        self["edges"], self["stale"] = edges, True

    def referred(self) -> None:
        if self.get("reference") is None and self["late_change"] is not None:
            late = self["late_change"]
            self["reference"] = set(W.pairs(self.edges_now())) - {tuple(pair) for pair in late["added"]} | {tuple(pair) for pair in late["removed"]}

    def whole(self, course) -> None:
        if not self.get("stale"):
            return
        listed = W.pairs(self["edges"])
        self["state"], self["stale"] = course.state(listed, self["state"]), False
        if self.get("reference") is not None:
            now = set(listed)
            self["late_change"] = {"contract": E.LATE_CHANGE_CONTRACT, "from_move": int(self["late_from"]), "added": sorted(now - self["reference"]), "removed": sorted(self["reference"] - now)}


class AtEverySize(P.QuietPhase):
    def __init__(self, runner, name: str = "engine", contract: str = CONTRACT):
        super().__init__(runner, P.SOONER, name)
        self.draws_by = contract

    def __call__(self, ctx, rng, state, energy, points, **given):
        segment, start, total = given.get("segment_start"), int(given.get("start_move") or 0), int(ctx.total_moves)
        if start >= total or not reaches(ctx):
            return super().__call__(ctx, rng, state, energy, points, **given)
        return self._made(ctx, rng, state, energy, points, start if segment is None else int(segment), start, total, **{key: value for key, value in given.items() if key not in ("segment_start", "start_move")})

    def _made(self, ctx, rng, state, energy, points, begin, start, total, *, attempted=None, proposed=None, accepted=None, trajectory=None, late_change=None, peak_edge_count=None, late_from_move=None, enforce_limits=False, stop_file=None,
              accounting=None, work_room=None, work_weights=None):
        n, acc = int(ctx.n), accounting if accounting is not None else E.new_accounting()
        late_from = begin + (E.ACCOUNTING_LATE_QUARTERS * (total - begin)) // 4
        if start == begin or acc["late"].get("from_move") != late_from:
            acc["late"] = {"from_move": late_from, **E._accounting_block()}
        armed = None if late_from_move is None or not start <= int(late_from_move) < total else int(late_from_move)
        at_looks = set(looks(n, begin, total))
        cuts = sorted({at for at in (begin, total, late_from, *at_looks, *(() if armed is None else (armed,))) if begin <= at <= total})
        held = Held(state=state, energy=energy, attempted=E._counter(attempted), proposed=E._counter(proposed), accepted=E._counter(accepted), trajectory=list(trajectory or []), late_change=late_change,
                    late_from=(late_change or {}).get("from_move"), peak=max(len(state.edge_list), int(peak_edge_count or 0)), spent=0)
        course = P.Course(ctx, self.runner, held["trajectory"], stop_file)
        stands = (held["trajectory"][-1] if held["trajectory"] else {}).get(P.STANDS)
        if stands is not None:
            held["trajectory"][-1] = {key: value for key, value in held["trajectory"][-1].items() if key != P.STANDS}
            stands = stands if int(stands["at"]) == start else None
        ended = None
        for from_, to in zip(cuts, cuts[1:], strict=False):
            if to <= start:
                continue
            at = max(from_, start)
            if at in at_looks:
                stands = self._weighed(ctx, held, at, stands)
            arm = at if armed is not None and at <= armed < to else None
            if arm is not None:
                held.update(reference=set(W.pairs(held.edges_now())), late_from=arm)
            given = {"ctx": ctx, "rng": rng, "held": held, "from_": from_, "to": to, "points": max(1, round(points * (to - from_) / (total - begin))), "stop_file": stop_file, "enforce_limits": enforce_limits, "work_room": work_room, "work_weights": work_weights}
            parts, left = [E.new_accounting()], at
            if stands is not None:
                ended, stands, left = self._stretch(parts[0], stands, at=at, **given)
            if ended is None and left is not None and left < to:
                held.whole(course)
                parts.append(E.new_accounting())
                ended, stands = self._by_the_engine(parts[-1], at=left, arm=arm if left == at else None, **given)
                held.update(edges=None, stale=False, reference=None)
            for part in parts:
                P.merged(acc, part)
                if from_ >= late_from:
                    P.merged(acc["late"], part)
                if part["last_decrease_move"] is not None:
                    acc["last_decrease_move"] = part["last_decrease_move"]
            if ended is None and work_room is not None and to < total and held["spent"] >= int(work_room):
                ended = {"reason": "work_budget", "at_move": to - 1, "units": held["spent"]}
            if ended is not None:
                break
        held.whole(course)
        if stands is not None and held["trajectory"]:
            held["trajectory"][-1] = dict(held["trajectory"][-1], **{P.STANDS: stands})
        if ended is not None and "trajectory_points" in ended:
            ended["trajectory_points"] = len(held["trajectory"])
        return held["state"], held["energy"], held["trajectory"], held["attempted"], held["proposed"], held["accepted"], held["late_change"], held["peak"], ended

    def _weighed(self, ctx, held: Held, at: int, stands: dict | None) -> dict | None:
        begun, n = time.process_time(), int(ctx.n)
        edges = in_order(held.edges_now())
        [row], [degrees] = C.told(n, edges, asked=(C.SHAPES,))
        found = dict(zip(C.TOLD, row.tolist(), strict=True))
        seen = {} if stands is None else {"changes": stands["changes"], "moves": at - stands["weighed"]}
        by = goes_on_by(ctx.candidate_spec, n, edges, C.most_of(degrees), engine=drawing(self.draws_by, ctx.candidate_spec, n), **seen)
        P.SPENT.add(P.made_with(self.draws_by), looks=1, looking_seconds=time.process_time() - begun)
        if by is None:
            return None
        held["edges"] = edges
        whole = math.fsum([ctx.p_add, ctx.p_del, ctx.p_swap])
        shares = {"add": ctx.p_add / whole, "delete": ctx.p_del / whole, "swap": ctx.p_swap / whole, "near_delete": 0.0, "near_add": 0.0, "near_none": 0.0, "made": ctx.p_swap / whole * C.exchanges_made(found, degrees)}
        return {"at": at, "look": at, "since": at if stands is None else stands["since"], "last": at, "shares": shares, BY: by, "weighed": at, "changes": 0}

    def _stretch(self, part: dict, stands: dict, *, ctx, rng, held: Held, from_, at, to, points, stop_file, enforce_limits, work_room, work_weights):
        n, spec, key, trajectory = int(ctx.n), ctx.candidate_spec, P.key_of(rng), held["trajectory"]
        engine = drawing(self.draws_by, spec, n)
        held.referred()
        cap = math.floor(float(ctx.mean_degree_cap) * n / 2.0) if enforce_limits and ctx.mean_degree_cap is not None else None
        marks, ended, left = marks_of(from_, at, to, points), None, None
        budgeted = None
        if work_room is not None:
            over = np.flatnonzero(held["spent"] + int(work_weights[0]) * (marks[:-1] + 1 - at) >= int(work_room))
            if len(over):
                marks = marks[:over[0] + 1]
                budgeted = {"reason": "work_budget", "at_move": int(marks[-1]), "units": held["spent"] + int(work_weights[0]) * (int(marks[-1]) + 1 - at)}
        first = P.asked_and_made(P.tries_of(stands["shares"], at - stands["look"]))
        base = [E._counter(held[side]) for side in ("attempted", "proposed", "accepted")]
        whole, pending, tally = Since(), Since(), np.zeros(3, dtype=np.int64)
        edges, energy, last, peak = held.edges_now(), held["energy"], int(stands["last"]), held["peak"]
        by, weighed, changes = stands[BY], int(stands["weighed"]), int(stands["changes"])
        kept = {"move": at - 1, "edges": edges, "energy": energy, "peak": peak, "last": last, BY: by, "weighed": weighed, "changes": changes, "again": None}
        stride, pieces, clock = E.structure_point_stride(n), [], time.process_time()

        def counts(done: int, taken: np.ndarray) -> tuple:
            now = P.asked_and_made(P.tries_of(stands["shares"], done - stands["look"]))
            return (*({kind: base[side][kind] + now[side][kind] - first[side][kind] for kind in KINDS} for side in (0, 1)), {kind: base[2][kind] + int(taken[place]) for place, kind in enumerate(KINDS)})

        while ended is None and left is None and len(marks):
            if stop_file is not None and os.path.exists(stop_file):
                ended = {"reason": "stop_requested", "at_move": kept["move"]}
                break
            again = LISTED_AGAIN if by == LISTS else min(max(LISTED_AGAIN, DRAWN_AGAIN_A_NODE * n), D.LOGGED_AS_ARRAYS)
            given = {"goal": int(marks[-1]) + 1, "last": last, "most": again - changes % again, "cap": cap}
            made = made_by(by, spec, n, edges, key, stop_file=stop_file, engine=engine, **given)
            events, stopped_by = len(made["when"]), made["ended"]
            if not pieces or pieces[-1]["by"] != made["by"]:
                pieces.append({"by": made["by"], "at": last if pieces else at, "changes": 0, "seconds": 0.0})
            pieces[-1]["changes"] += events
            capped = stopped_by == "mean_degree_cap"
            known = len(marks) if stopped_by in ("target", "at_rest") else int(np.searchsorted(marks + 1, made["last"], side="left" if capped else "right"))
            told = np.append(marks[:known], made["last"] - 1) if capped else marks[:known]
            energies, links = np.append(energy, energy + np.cumsum(made["price"])), np.append(len(edges), len(edges) + np.cumsum(W.STEP[made["kind"]]))
            by_kind = np.zeros((events + 1, 3), dtype=np.int64)
            by_kind[np.arange(1, events + 1), W.OF_KIND[made["kind"]]] = 1
            by_kind = tally + np.cumsum(by_kind, axis=0)
            if len(told):
                asked = [C.SHAPES | (C.WHOLE if (len(trajectory) + place) % stride == 0 else 0) for place in range(len(told))]
                rows, degrees = C.told(n, edges, made["when"], made["who"], told + 1.0, asked)
                for place, move in enumerate(told.tolist()):
                    change = int(rows[place, 1])
                    trajectory.append(point(spec, n, move, dict(zip(C.TOLD, rows[place].tolist(), strict=True)), degrees[place], float(energies[change]), counts(move + 1, by_kind[change]), bool(asked[place] & C.WHOLE), int(stands["since"])))
                until = int(rows[-1, 1])
                whole.take(pending)
                whole.add(made["kind"][:until], made["price"][:until], made["when"][:until])
                pending = Since()
                kept = {"move": int(told[-1]), "edges": None, "energy": float(energies[until]), "peak": max(peak, int(links[:until + 1].max())), "last": int(made["when"][until - 1]) if until else last, BY: by, "weighed": weighed, "changes": changes + until,
                        "again": None if until == events else (edges, dict(given, goal=int(told[-1]) + 1))}
                marks = marks[known:]
            else:
                until = 0
            pending.add(made["kind"][until:], made["price"][until:], made["when"][until:])
            peak, energy, tally, last, changes = max(peak, int(links.max())), float(energies[-1]), by_kind[-1], made["last"], changes + events
            edges = after(edges, made["who"]) if stopped_by == "room" else made["edges"] if events else edges
            if capped:
                ended = {"reason": "mean_degree_cap", "at_move": last - 1, "at_sweep": (last - 1) // max(1, n), "mean_degree_at_stop": 2.0 * len(edges) / n, "cap": float(ctx.mean_degree_cap), "trajectory_points": len(trajectory)}
            elif stopped_by == "stopped":
                ended = {"reason": "stop_requested", "at_move": kept["move"]}
            elif stopped_by == "room":
                goes = goes_on_by(spec, n, edges, D.FULLEST + 1, engine=engine) if int(n) > B.LARGEST else LISTS
                if goes is None:
                    left = max(last, kept["move"] + 1)
                by, weighed, changes = goes or by, last, 0
            elif events and changes % again == 0:
                goes = goes_on_by(spec, n, edges, int(np.bincount(edges.reshape(-1), minlength=1).max()) if by == LISTS else D.FULLEST, bound=made["bound"], changes=again, moves=last - weighed, engine=engine)
                if goes == DRAWS and by == LISTS:
                    edges = in_order(edges)
                by, weighed, changes = goes or by, last, 0
            if len(told) and until == events:
                kept.update(edges=edges, weighed=weighed, changes=changes, **{BY: by})
            pieces[-1]["seconds"] += time.process_time() - clock
            clock = time.process_time()
        if ended is None and budgeted is not None and left is None:
            ended = budgeted
        if left is not None:
            whole.take(pending)
            kept = {"move": left - 1, "edges": edges, "energy": energy, "peak": peak, "last": last, BY: by, "weighed": weighed, "changes": changes, "again": None}
        elif kept["again"] is not None:
            from_edges, given = kept["again"]
            kept["edges"] = made_by(kept[BY], spec, n, from_edges, key, seconds=math.inf, engine=engine, **given)["edges"]
        done = kept["move"] + 1
        went(pieces, n, done, 0 if left is not None else pending.changes)
        attempted, proposed, accepted = counts(done, whole.kinds)
        held["spent"] += 0 if work_room is None else int(work_weights[0]) * (done - at)
        whole.counted(part, stands["shares"], stands["look"], at, done)
        held.now(kept["edges"])
        held.update(energy=kept["energy"], attempted=attempted, proposed=proposed, accepted=accepted, peak=kept["peak"])
        return ended, dict(stands, at=done, last=kept["last"], **{BY: kept[BY], "weighed": kept["weighed"], "changes": kept["changes"]}), left


def point(spec: dict, n: int, move: int, row: dict, degrees: np.ndarray, energy: float, counts: tuple, structure: bool, since: int) -> dict:
    sums = [float(int((C.degrees_to(len(degrees)) ** power * degrees).sum())) for power in (1, 2, 3, 4)]
    mean, terms, over = sums[0] / max(1, n), C.terms_of(spec, n, row, degrees), max(1, n)
    total = 0.0
    for term in terms:
        total += term["energy_component"]
    return {"move": move, "energy": energy, "edges": row["edges"], "mean_degree": mean, "max_degree": C.most_of(degrees), "isolated_fraction": int(degrees[0]) / over, "degree_variance": max(0.0, sums[1] / over - mean * mean), "degree_second_moment": sums[1] / over,
            "degree_third_moment": sums[2] / over, "degree_fourth_moment": sums[3] / over, "active_term_components": terms, "term_energy_sum": total, "term_energy_residual": float(energy - total),
            **{f"{side}_{kind}": held[kind] for side, held in zip(("attempted", "proposed", "accepted"), counts, strict=True) for kind in KINDS},
            **({name: row[key] for name, key in (("components", "components"), ("largest_component", "largest_component"), ("triangles", "triangle_count"))} if structure else {}), P.SINCE: since}


def over(name: str, contract: str = CONTRACT):
    from graph_scale_dynamics.services.worker import engine_registry as R
    from graph_scale_dynamics.services.worker import random_sources
    runner, draws = R.runner_of(name)

    def run_simulation(candidate_spec: dict, n: int, seed: int, **given) -> dict:
        return E.run_simulation(candidate_spec, n, seed, chain_runner=random_sources.runner_for(seed, AtEverySize(runner, name, contract), draws, name), **given)
    return run_simulation


__all__ = ["AtEverySize", "BY", "CONTRACT", "DRAWS", "EARLY", "LISTS", "SAID", "SETTLED", "after", "can_move", "covers", "drawing", "goes_on_by", "in_order", "looks", "marks_of", "over", "point", "reaches", "worth"]
