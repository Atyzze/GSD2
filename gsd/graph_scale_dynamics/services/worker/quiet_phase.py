from __future__ import annotations

import hashlib
import math
import os
import time

import numpy as np

from graph_scale_dynamics.engine import engine as E
from graph_scale_dynamics.research import quiet_moves as Q
from graph_scale_dynamics.services.worker import quiet_engines

KEY, CONTRACT, SOONER, DRAWN, EVERY_SIZE, SETTLED = "quiet_phase", "gsd-quiet-phase-1", "gsd-quiet-phase-2", "gsd-quiet-phase-3", "gsd-quiet-phase-4", "gsd-quiet-phase-5"
CONTRACTS = (CONTRACT, SOONER, DRAWN, EVERY_SIZE, SETTLED)
LARGEST = 1024
FROM_SWEEPS, LOOKS_A_DOUBLING = 1000, 8
FEWEST_TRIES, SQUARE_TRIES, OTHER_TRIES = 40, 8, 1
WEIGHED_IN = 2
SOON_TRIES, SOON_NODES, SOON_TO, SOON_LARGER, SOON_DEGREE, SOON_DEGREE_OVERLAP = 5, 18, 256, 40, 12.0, 5.0
PROBED_FROM = 256
LONGEST, LONGEST_DRAWN, BY_SPARSE = 2 ** 46, 2 ** 52, 1024
AT_A_TIME, SECONDS_AT_A_TIME = 1 << 14, 2.0
SINCE, STANDS = "quiet_since", "quiet_stands"
RECORDED, FROM_SWEEP = "quiet", "quiet_from_sweep"
REPORT_KEY, REPORT_CONTRACT = "run_report", "gsd-run-report-1"
LOWEST_KEY = "lowest_by"
REPORT, EFFORT, COURSE = "report", "effort", "course"
NAMES = {"gsd-quiet-moves-2": "quiet", "gsd-sheet-moves-1": "sheet", "gsd-babe-moves-1": "babe", "gsd-babe-draws-1": "babe draws", "gsd-babe-late-1": "babe late"}
SAME_ENERGY = 1e-9
PARTS = ("add", "delete", "swap", "made", "near_add", "near_delete", "near_none")
SAID = (f"from {FROM_SWEEPS:,} sweeps on, eight times in every doubling of a run, the chance that its next move is taken is worked out from its graph; where the study's engine would refuse more moves before the next one than "
        f"weighing one change is worth, the run goes on to the next such look without making the refused moves (research/quiet_moves.py), and by the study's engine otherwise. A change is taken to be worth {FEWEST_TRIES} moves a node, "
        f"or {SQUARE_TRIES} times the square of the mean degree where the law counts squares ({OTHER_TRIES} times where it does not), whichever is more; and a graph is weighed only where the stretch to the next look is {WEIGHED_IN} changes long. The law of motion is the same, move by move; the random numbers of that stretch are a counter's, "
        f"keyed by the state of the run's own source. The looks stand at sweeps fixed beforehand, so a run stopped, saved or filmed is the same run. For graphs to {LARGEST:,} nodes. And no run ends for having stood still "
        f"while its graph can still move and stands above the lowest energy of its law: it goes on, to {LONGEST:.0e} moves at the most, as its refused moves cost nothing. {SOONER} is the same but for what a change is taken to be worth, since "
        f"the sheet engine makes one at far less: {SOON_TRIES} tries a node, or a try a node for every {SOON_NODES} nodes, whichever is more, to {SOON_TO} nodes, and {SOON_LARGER} above, for a graph of mean degree {SOON_DEGREE:g} at the most ({SOON_DEGREE_OVERLAP:g} "
        f"where the law counts the overlap of squares); denser ones as before. And below {PROBED_FROM} nodes, where no probe gives a number, a run is not probed along its way. {DRAWN} is the second, and for graphs from 256 nodes on of the laws the babe engines cover what services/worker/drawn_stretches.py says of itself, to 32,768 nodes. {EVERY_SIZE} and {SETTLED} are what services/worker/drawn_at_every_size.py says of itself")


def asked(one_shot: dict | None) -> bool:
    found = (one_shot or {}).get(KEY)
    if found not in (None, *CONTRACTS):
        raise ValueError(f"the quiet phase is made by {' or '.join(CONTRACTS)} in this build, not by {found!r}")
    return found is not None


def _known() -> dict[str, tuple[str, ...]]:
    from graph_scale_dynamics.research.degree_screen import CHORDS_CONTRACT
    return {KEY: CONTRACTS, REPORT_KEY: (REPORT_CONTRACT,), LOWEST_KEY: (CHORDS_CONTRACT,)}


def of_limits(spec: dict | None) -> dict:
    limits = (spec or {}).get("limits") or {}
    return {key: limits[key] for key in _known() if limits.get(key) is not None}


def without_probes_none_reads(spec: dict | None, n: int) -> dict:
    return {"probe_share_along": 0.0} if of_limits(spec).get(KEY) in (SOONER, DRAWN, EVERY_SIZE, SETTLED) and int(n) < PROBED_FROM else {}


def problems(limits: dict) -> list[str]:
    wrong = [f"limits.{key} is {' or '.join(contracts)} in this build" for key, contracts in _known().items() if limits.get(key) not in (None, *contracts)]
    if limits.get(REPORT_KEY) is not None and limits.get(KEY) is None:
        wrong.append(f"limits.{REPORT_KEY} needs limits.{KEY}: it is written beside what the quiet phase says of a run")
    return wrong


def reports(one_shot: dict | None) -> bool:
    return asked(one_shot) and (one_shot or {}).get(REPORT_KEY) == REPORT_CONTRACT


def lowest_as_asked(one_shot: dict | None):
    from graph_scale_dynamics.research import degree_screen
    return degree_screen.chords_counted((one_shot or {}).get(LOWEST_KEY) == degree_screen.CHORDS_CONTRACT)


class Effort:
    def __init__(self):
        self.begin()

    def begin(self, held: dict | None = None) -> None:
        self.before, self.since = float((held or {}).get("cpu_seconds") or 0.0), time.process_time()
        self.quiet = {str(name): dict(row) for name, row in ((held or {}).get("quiet") or {}).items()}
        self.course = [dict(one) for one in (held or {}).get(COURSE) or []]
        self.parts = [[] for _ in self.course]

    def went(self, by: str, n: int, at: int, done: int, changes: int, seconds: float) -> None:
        begun, ended = round(at / n, 6), round(done / n, 6)
        if ended <= begun:
            return
        while self.course and self.course[-1]["from"] >= begun:
            self.course.pop()
            self.parts.pop()
        while self.course and self.course[-1]["to"] > begun and self.parts[-1]:
            was, its_changes, its_seconds = self.parts[-1].pop()
            self.course[-1].update(to=was, changes=self.course[-1]["changes"] - its_changes, seconds=round(self.course[-1]["seconds"] - its_seconds, 3))
        if not self.course or self.course[-1]["by"] != by or self.course[-1]["to"] != begun:
            self.course.append({"by": by, "from": begun, "to": begun, "changes": 0, "seconds": 0.0})
            self.parts.append([])
        last = self.course[-1]
        self.parts[-1].append((begun, int(changes), seconds))
        last.update(to=ended, changes=last["changes"] + int(changes), seconds=round(last["seconds"] + seconds, 3))

    def add(self, name: str, **more) -> None:
        held = self.quiet.setdefault(name, {})
        for key, value in more.items():
            held[key] = held.get(key, 0) + value

    def said(self) -> dict:
        why = quiet_engines.left()
        return {**({} if why is None else {"left_out": why}), "cpu_seconds": round(self.before + time.process_time() - self.since, 3), "quiet": {name: {key: round(value, 3) for key, value in row.items()} for name, row in sorted(self.quiet.items())}, **({COURSE: [dict(one) for one in self.course]} if self.course else {})}


SPENT = Effort()


def reached(ended: dict | None, to: int) -> int:
    return int(to) if ended is None or ended.get("at_move") is None else int(ended["at_move"]) + 1


def made_with(contract: str) -> str:
    from graph_scale_dynamics.domain.version import BUILD_NUMBER
    return f"{contract}, build {BUILD_NUMBER}"


def looks(n: int, begin: int, end: int) -> list[int]:
    out, power = [], 0
    while FROM_SWEEPS * 2 ** power * n < end:
        out += [at for part in range(LOOKS_A_DOUBLING) if begin <= (at := n * FROM_SWEEPS * 2 ** power * (LOOKS_A_DOUBLING + part) // LOOKS_A_DOUBLING) < end]
        power += 1
    return out


def worth_a_change(spec: dict, n: int, edges: int, contract: str = CONTRACT) -> float:
    dense = SOON_DEGREE_OVERLAP if any(term["op"] == "square_edge_overlap" for term in spec["terms"]) else SOON_DEGREE
    if contract == CONTRACT or 2.0 * int(edges) / int(n) > dense:
        return tries_a_change(spec, n, edges)
    return int(n) * (max(float(SOON_TRIES), int(n) / SOON_NODES) if int(n) <= SOON_TO else float(SOON_LARGER))


def tries_a_change(spec: dict, n: int, edges: int) -> float:
    counts_squares = any("square_" in term["op"] and not term["op"].startswith("degree") for term in spec["terms"])
    return int(n) * max(float(FEWEST_TRIES), (SQUARE_TRIES if counts_squares else OTHER_TRIES) * (2.0 * int(edges) / int(n)) ** 2)


def stretch_from(n: int, at: int) -> int:
    whole = FROM_SWEEPS * int(n)
    while 2 * whole <= int(at):
        whole *= 2
    return whole // LOOKS_A_DOUBLING


def is_quiet(chance: float, tries: float) -> bool:
    return chance * tries < 1.0


def drawn(spec: dict, n: int, contract: str) -> bool:
    if contract in (EVERY_SIZE, SETTLED):
        from graph_scale_dynamics.services.worker import drawn_at_every_size
        return drawn_at_every_size.covers(spec, n)
    if contract != DRAWN:
        return False
    from graph_scale_dynamics.services.worker import drawn_stretches
    return drawn_stretches.covers(spec, n)


def covers(ctx, contract: str = CONTRACT) -> bool:
    return ((int(ctx.n) <= LARGEST or drawn(ctx.candidate_spec, ctx.n, contract)) and not float(ctx.proposal_locality or 0.0) and getattr(ctx, "cooling_moves", None) is None and not getattr(ctx, "local_walk", False)
            and Q.covers(ctx.candidate_spec))


def key_of(rng) -> int:
    _version, words, _gauss = rng.getstate()
    return int.from_bytes(hashlib.sha256(b"".join(int(word).to_bytes(4, "little") for word in words)).digest()[:8], "little")


class Edges:
    def __init__(self, n: int, listed):
        self.n, self.listed = int(n), [(int(u), int(v)) for u, v in listed]
        self.at = {pair: place for place, pair in enumerate(self.listed)}

    def add(self, a: int, b: int) -> None:
        pair = (a, b) if a < b else (b, a)
        self.at[pair] = len(self.listed)
        self.listed.append(pair)

    def drop(self, a: int, b: int) -> None:
        pair = (a, b) if a < b else (b, a)
        place, last = self.at.pop(pair), self.listed.pop()
        if last != pair:
            self.listed[place] = last
            self.at[last] = place

    def change(self, kind: str, a: int, b: int, c: int, d: int) -> None:
        if kind == "swapped":
            self.drop(a, b)
            self.drop(c, d)
            self.add(a, c)
            self.add(b, d)
        elif kind.startswith("added"):
            self.add(a, b)
        else:
            self.drop(a, b)


def made_of_swaps(n: int, listed: list) -> float:
    from scipy import sparse
    m = len(listed)
    if m < 2:
        return 0.0
    ends = np.array(listed)
    linked = sparse.csr_array((np.ones(2 * m, dtype=np.int64), (np.concatenate([ends[:, 0], ends[:, 1]]), np.concatenate([ends[:, 1], ends[:, 0]]))), shape=(n, n))
    shared, degree = sparse.triu(linked @ linked, 1), np.bincount(ends.ravel(), minlength=n)
    beside = int(((degree[ends[:, 0]] - 1) * (degree[ends[:, 1]] - 1)).sum()) - int(shared.multiply(linked).sum())
    squares_twice = int((shared.data * (shared.data - 1) // 2).sum())
    return max(0.0, (m * (m - 1) - int((degree * (degree - 1)).sum()) - beside + squares_twice) / (m * (m - 1)))


def shares_of(ctx, edges: Edges) -> dict:
    n, m, near = int(ctx.n), len(edges.listed), float(getattr(ctx, "locality", 0.0) or 0.0)
    whole = math.fsum([ctx.p_add, ctx.p_del, ctx.p_swap])
    if n > BY_SPARSE and not near:
        swap = ctx.p_swap / whole
        return {"add": ctx.p_add / whole, "delete": ctx.p_del / whole, "swap": swap, "near_delete": 0.0, "near_add": 0.0, "near_none": 0.0, "made": swap * made_of_swaps(n, edges.listed)}
    linked = np.zeros((n, n), dtype=np.float32)
    if m:
        ends = np.array(edges.listed)
        linked[ends[:, 0], ends[:, 1]] = linked[ends[:, 1], ends[:, 0]] = 1.0
    shared, degree = np.rint(linked @ linked).astype(np.int64), linked.sum(1).astype(np.int64)
    made = 0.0
    if m > 1:
        beside = sum(int((degree[u] - 1) * (degree[v] - 1) - shared[u, v]) for u, v in edges.listed)
        squares_twice = int((shared[np.triu_indices(n, 1)] * (shared[np.triu_indices(n, 1)] - 1) // 2).sum())
        made = max(0.0, (m * (m - 1) - int((degree * (degree - 1)).sum()) - beside + squares_twice) / (m * (m - 1)))
    wedges = degree * (degree - 1)
    closed = np.divide((linked * shared).sum(1), wedges, out=np.zeros(n), where=wedges > 0)
    found = {"add": (1 - near) * ctx.p_add / whole, "delete": (1 - near) * ctx.p_del / whole, "swap": (1 - near) * ctx.p_swap / whole,
             "near_delete": near * float(closed.sum()) / n, "near_add": near * float(((wedges > 0) - closed).sum()) / n, "near_none": near * int((wedges == 0).sum()) / n}
    found["made"] = found["swap"] * made
    return found


def tries_of(shares: dict, tries: int) -> dict:
    told = {name: int(math.floor(shares[name] * tries)) for name in PARTS}
    told["add"] = tries - sum(told[name] for name in PARTS if name not in ("add", "made"))
    return told


def asked_and_made(told: dict) -> tuple[dict, dict]:
    asked_for = {"add": told["add"] + told["near_add"] + told["near_none"], "delete": told["delete"] + told["near_delete"], "swap": told["swap"]}
    return asked_for, {"add": told["add"] + told["near_add"], "delete": told["delete"] + told["near_delete"], "swap": told["made"]}


def merged(whole: dict, part: dict) -> None:
    whole["work"] += part["work"]
    for name, value in part["parts"].items():
        whole["parts"][name] += value
    for name, value in part["counts"].items():
        whole["counts"][name] += value
    for side, held in part["delta_h_log2"].items():
        for name, value in held.items():
            whole["delta_h_log2"][side][name] = whole["delta_h_log2"][side].get(name, 0) + value


class Course:
    def __init__(self, ctx, runner, trajectory: list, stop_file):
        self.ctx, self.runner, self.trajectory, self.stop_file = ctx, runner, trajectory, stop_file

    def state(self, edges: list, held=None):
        chain = {"edge_list": edges, "ended": {"reason": "read"}, "non_edge_fast_path_hits": int(getattr(held, "non_edge_fast_path_hits", 0)), "non_edge_exact_fallbacks": int(getattr(held, "non_edge_exact_fallbacks", 0))}
        rebuild = getattr(self.runner, "rebuild", None)
        if rebuild is not None:
            return rebuild(self.ctx, chain, stop_file=None)
        return E._rebuild_in_python(chain, n=self.ctx.n, spec_ops=self.ctx.spec_ops, apply_edge=self.ctx.apply_edge, energy=0.0, stop_file=None)[0]

    def point(self, move: int, edges: list, energy, counts: tuple, before: dict | None) -> dict:
        n, (attempted, proposed, accepted) = int(self.ctx.n), counts
        said = {f"{side}_{kind}": held[kind] for side, held in (("attempted", attempted), ("proposed", proposed), ("accepted", accepted)) for kind in ("add", "delete", "swap")}
        structure = len(self.trajectory) % E.structure_point_stride(n) == 0
        if before is not None and not structure:
            return dict({key: value for key, value in before.items() if key not in ("components", "largest_component", "triangles", STANDS)}, move=move, **said)
        state = self.state(edges)
        degs = [len(near) for near in state.adj]
        sums = [float(sum(d ** power for d in degs)) for power in (1, 2, 3, 4)]
        mean = sums[0] / max(1, n)
        terms, total = [], 0.0
        for index, term in enumerate(self.ctx.candidate_spec["terms"]):
            op, params = term["op"], dict(term.get("params") or {})
            k = int(params.get("k", 0))
            observable = {"edge_count": lambda: float(len(edges)), "degree_square_sum": lambda: sums[1], "wedge_count": lambda: float(sum(d * (d - 1) / 2 for d in degs)),
                          "degree_cube_sum": lambda: sums[2], "degree_fourth_sum": lambda: sums[3], "degree_anchor": lambda: float(sum((d - k) ** 2 for d in degs)),
                          "degree_anchor_abs": lambda: float(sum(abs(d - k) for d in degs))}.get(op, lambda: float(state.ledgers.get(op, 0.0)))()
            coeff = float(E.coefficient(term, n))
            total += coeff * observable
            terms.append({"term_index": index, "op": op, "params": params, "scale": (term.get("coeff") or {}).get("scale", "one"), "coefficient": coeff, "observable": observable, "energy_component": coeff * observable})
        return {"move": move, "energy": energy, "edges": len(edges), "mean_degree": mean, "max_degree": max(degs) if degs else 0, "isolated_fraction": sum(1 for d in degs if d == 0) / max(1, n),
                "degree_variance": max(0.0, sums[1] / max(1, n) - mean * mean), "degree_second_moment": sums[1] / max(1, n), "degree_third_moment": sums[2] / max(1, n), "degree_fourth_moment": sums[3] / max(1, n),
                "active_term_components": terms, "term_energy_sum": total, "term_energy_residual": float(energy - total), **said, **(E.trajectory_structure(state.adj, n) if structure else {})}


class QuietPhase:
    def __init__(self, runner, contract: str = CONTRACT, name: str = "engine"):
        self.runner, self.contract, self.name = runner, contract, name

    def __getattr__(self, name):
        return getattr(self.__dict__["runner"], name)

    def __call__(self, ctx, rng, state, energy, points, *, start_move=0, attempted=None, proposed=None, accepted=None, trajectory=None, late_change=None, peak_edge_count=None, late_from_move=None,
                 enforce_limits=False, segment_start=None, stop_file=None, accounting=None, work_room=None, work_weights=None):
        begin, total, start = start_move if segment_start is None else int(segment_start), int(ctx.total_moves), int(start_move)
        if start >= total or not covers(ctx, self.contract):
            clock, was = time.process_time(), sum(E._counter(accepted).values())
            made = self.runner(ctx, rng, state, energy, points, start_move=start_move, attempted=attempted, proposed=proposed, accepted=accepted, trajectory=trajectory, late_change=late_change,
                               peak_edge_count=peak_edge_count, late_from_move=late_from_move, enforce_limits=enforce_limits, segment_start=segment_start, stop_file=stop_file, accounting=accounting,
                               **({} if work_room is None else {"work_room": work_room, "work_weights": work_weights}))
            SPENT.went(self.name, int(ctx.n), start, reached(made[-1], total), sum(E._counter(made[5]).values()) - was, time.process_time() - clock)
            return made
        acc = accounting if accounting is not None else E.new_accounting()
        late_from = begin + (E.ACCOUNTING_LATE_QUARTERS * (total - begin)) // 4
        if start == begin or acc["late"].get("from_move") != late_from:
            acc["late"] = {"from_move": late_from, **E._accounting_block()}
        at_looks = set(looks(int(ctx.n), begin, total))
        cuts = sorted({begin, total, late_from, *at_looks, *([] if late_from_move is None or not begin < int(late_from_move) < total else [int(late_from_move)])} - ({late_from} if late_from >= total else set()))
        held = {"state": state, "energy": energy, "attempted": E._counter(attempted), "proposed": E._counter(proposed), "accepted": E._counter(accepted), "trajectory": list(trajectory or []),
                "late_change": late_change, "peak": max(len(state.edge_list), int(peak_edge_count or 0)), "spent": 0}
        stands = (held["trajectory"][-1] if held["trajectory"] else {}).get(STANDS)
        if stands is not None:
            held["trajectory"][-1] = {key: value for key, value in held["trajectory"][-1].items() if key != STANDS}
            stands = stands if int(stands["at"]) == start else None
        for from_, to in zip(cuts, cuts[1:], strict=False):
            if to <= start:
                continue
            at = max(from_, start)
            if at in at_looks:
                stands, stopped = self._looked(ctx, held, at, stands, stop_file)
                if stopped:
                    ended = {"reason": "stop_requested", "at_move": at - 1}
                    break
            given = {"ctx": ctx, "rng": rng, "held": held, "from_": from_, "at": at, "to": to, "points": max(1, round(points * (to - from_) / (total - begin))), "stop_file": stop_file, "enforce_limits": enforce_limits,
                     "arm": None if late_from_move is None or not at <= int(late_from_move) < to else int(late_from_move), "work_room": work_room, "work_weights": work_weights}
            part = E.new_accounting()
            ended, stands = self._by_the_engine(part, **given) if stands is None else self._drawn(part, stands, **given) if stands.get("by") == "draws" else self._by_lists(part, stands, **given)
            merged(acc, part)
            if from_ >= late_from:
                merged(acc["late"], part)
            if part["last_decrease_move"] is not None:
                acc["last_decrease_move"] = part["last_decrease_move"]
            if ended is None and work_room is not None and to < total and held["spent"] >= int(work_room):
                ended = {"reason": "work_budget", "at_move": to - 1, "units": held["spent"]}
            if ended is not None:
                break
        if stands is not None and held["trajectory"]:
            held["trajectory"][-1] = dict(held["trajectory"][-1], **{STANDS: stands})
        if ended is not None and "trajectory_points" in ended:
            ended["trajectory_points"] = len(held["trajectory"])
        return (held["state"], held["energy"], held["trajectory"], held["attempted"], held["proposed"], held["accepted"], held["late_change"], held["peak"], ended)

    def _looked(self, ctx, held: dict, at: int, stands: dict | None, stop_file) -> tuple[dict | None, bool]:
        edges = Edges(ctx.n, held["state"].edge_list)
        if drawn(ctx.candidate_spec, ctx.n, self.contract):
            from graph_scale_dynamics.services.worker import drawn_stretches
            begun = time.process_time()
            by = drawn_stretches.goes_on_by(ctx.candidate_spec, ctx.n, edges.listed)
            SPENT.add(made_with(self.contract), looks=1, looking_seconds=time.process_time() - begun)
            return {"at": at, "look": at, "since": at if stands is None else stands["since"], "last": at if stands is None else stands["last"], "shares": shares_of(ctx, edges), "by": by}, False
        tries = worth_a_change(ctx.candidate_spec, ctx.n, len(edges.listed), self.contract)
        if stretch_from(ctx.n, at) < WEIGHED_IN * tries:
            return None, False
        begun = time.process_time()
        chance, engine = quiet_engines.chance(ctx.candidate_spec, ctx.n, edges.listed, enough=tries, stop_file=stop_file)
        SPENT.add(made_with(engine), looks=1, looking_seconds=time.process_time() - begun)
        if chance is None:
            return stands, True
        if not is_quiet(chance, tries):
            return None, False
        return {"at": at, "look": at, "since": at if stands is None else stands["since"], "last": at if stands is None else stands["last"], "shares": shares_of(ctx, edges)}, False

    def _drawn(self, part: dict, stands: dict, **given):
        from graph_scale_dynamics.services.worker import drawn_stretches
        ended, stands, left = drawn_stretches.stretch(self, part, stands, **given)
        return self._without_refusals(part, stands, **{**given, "at": int(stands["at"]), "arm": None}) if left else (ended, stands)

    def _by_lists(self, part: dict, stands: dict, **given):
        ended, stands = self._without_refusals(part, stands, **given)
        at = int(stands["at"])
        return self._drawn(part, stands, **{**given, "at": at, "arm": None}) if ended is None and stands.get("by") == "draws" and at < given["to"] else (ended, stands)

    def _by_the_engine(self, part: dict, *, ctx, rng, held, from_, at, to, points, stop_file, enforce_limits, arm, work_room, work_weights):
        whole, ctx.total_moves = ctx.total_moves, to
        clock, was = time.process_time(), sum(held["accepted"].values())
        try:
            state, energy, trajectory, attempted, proposed, accepted, late_change, peak, ended = self.runner(
                ctx, rng, held["state"], held["energy"], points, start_move=at, segment_start=from_, attempted=held["attempted"], proposed=held["proposed"], accepted=held["accepted"], trajectory=held["trajectory"],
                late_change=held["late_change"], peak_edge_count=held["peak"], late_from_move=arm, enforce_limits=enforce_limits, stop_file=stop_file, accounting=part,
                **({} if work_room is None else {"work_room": max(1, int(work_room) - held["spent"]), "work_weights": work_weights}))
        finally:
            ctx.total_moves = whole
        if ended is not None and ended.get("reason") == "work_budget":
            ended = dict(ended, units=int(ended["units"]) + held["spent"])
        held["spent"] += 0 if work_room is None else E.units_of_an_accounting(part, work_weights)
        held.update(state=state, energy=energy, trajectory=trajectory, attempted=attempted, proposed=proposed, accepted=E._counter(accepted), late_change=late_change, peak=peak)
        SPENT.went(self.name, int(ctx.n), at, reached(ended, to), sum(held["accepted"].values()) - was, time.process_time() - clock)
        return ended, None

    def _without_refusals(self, part: dict, stands: dict, *, ctx, rng, held, from_, at, to, points, stop_file, enforce_limits, arm, work_room, work_weights):
        n, spec, key, clock, engine = int(ctx.n), ctx.candidate_spec, key_of(rng), time.process_time(), None
        course = Course(ctx, self.runner, held["trajectory"], stop_file)
        edges, energy = Edges(n, held["state"].edge_list), held["energy"]
        cap = math.floor(float(ctx.mean_degree_cap) * n / 2.0) if enforce_limits and ctx.mean_degree_cap is not None else None
        reference = set(edges.listed) if arm is not None else None if held["late_change"] is None else (
            {tuple(pair) for pair in edges.listed} - {tuple(pair) for pair in held["late_change"]["added"]} | {tuple(pair) for pair in held["late_change"]["removed"]})
        late_from = arm if arm is not None else (held["late_change"] or {}).get("from_move")
        every, first = max(1, (to - from_) // max(1, points)), tries_of(stands["shares"], at - stands["look"])
        base = [E._counter(held[side]) for side in ("attempted", "proposed", "accepted")]
        peak, last, taken, before, ended = held["peak"], int(stands["last"]), [], None, None
        kept = {"move": at - 1, "edges": list(edges.listed), "energy": energy, "taken": 0, "peak": peak, "last": last, "trajectory": len(course.trajectory), "recorded": False}

        tally, listed, over_to_draws = E._counter(), int(stands.get("listed", 0)), False
        weighed = None
        if stands.get("by") == "lists":
            from graph_scale_dynamics.services.worker import drawn_stretches as weighed

        def counts(done: int) -> tuple:
            told = tries_of(stands["shares"], done - stands["look"])
            now, was = asked_and_made(told), asked_and_made(first)
            return (*({kind: base[side][kind] + now[side][kind] - was[side][kind] for kind in ("add", "delete", "swap")} for side in (0, 1)),
                    {kind: base[2][kind] + tally[kind] for kind in ("add", "delete", "swap")})

        def recorded(move: int, changed: bool) -> None:
            nonlocal before
            before = dict(course.point(move, edges.listed, energy, counts(move + 1), None if changed else before), **{SINCE: stands["since"]})
            course.trajectory.append(before)
            kept.update(move=move, edges=list(edges.listed), energy=energy, taken=len(taken), peak=peak, last=last, trajectory=len(course.trajectory), recorded=True)

        def mark_after(move: int) -> int:
            return min(from_ + every * (-(-(move - from_) // every)), to - 1)

        mark, changed = mark_after(at), True
        while ended is None and mark < to and not over_to_draws:
            if stop_file is not None and os.path.exists(stop_file):
                ended = {"reason": "stop_requested", "at_move": kept["move"]}
                break
            begun = time.process_time()
            made = quiet_engines.run(spec, n, edges.listed, key, moves_to=float(to), last=float(last), most=AT_A_TIME, most_edges=cap, seconds=SECONDS_AT_A_TIME, stop_file=stop_file, log=True)
            engine = made["contract"]
            SPENT.add(made_with(engine), changes=len(made["log"]), changing_seconds=time.process_time() - begun)
            for when, change, (kind, a, b, c, d) in made["log"]:
                while mark < to and mark + 1 < when:
                    recorded(mark, changed)
                    changed, mark = False, mark_after(mark + 1) if mark < to - 1 else to
                name = Q.KINDS[kind]
                edges.change(name, a, b, c, d)
                energy, last, changed = energy + change, int(when), True
                peak = max(peak, len(edges.listed))
                one = ("swap" if name == "swapped" else "add" if name.startswith("added") else "delete", "local" if name.endswith("nearby") else "global", change, last)
                taken.append(one)
                tally[one[0]] += 1
                if weighed is not None and last < to and (listed + len(taken)) % weighed.WEIGHED_AGAIN == 0 and weighed.goes_on_by(spec, n, edges.listed) == weighed.BY_DRAWS:
                    recorded(last - 1, True)
                    over_to_draws = True
                    break
            if over_to_draws:
                break
            if made["ended"] == "mean_degree_cap":
                recorded(last - 1, True)
                ended = {"reason": "mean_degree_cap", "at_move": last - 1, "at_sweep": (last - 1) // max(1, n), "mean_degree_at_stop": 2.0 * len(edges.listed) / n, "cap": float(ctx.mean_degree_cap), "trajectory_points": len(course.trajectory)}
            elif made["ended"] in ("target", "at_rest"):
                while mark < to:
                    recorded(mark, changed)
                    changed, mark = False, mark_after(mark + 1) if mark < to - 1 else to
            elif made["ended"] == "stopped":
                ended = {"reason": "stop_requested", "at_move": kept["move"]}
            elif work_room is not None and kept["recorded"] and held["spent"] + int(work_weights[0]) * (kept["move"] + 1 - at) >= int(work_room):
                ended = {"reason": "work_budget", "at_move": kept["move"], "units": held["spent"] + int(work_weights[0]) * (kept["move"] + 1 - at)}
        done = kept["move"] + 1
        del taken[kept["taken"]:]
        tally.update(E._counter())
        for one in taken:
            tally[one[0]] += 1
        attempted, proposed, accepted = counts(done)
        self._counted(part, stands["shares"], stands["look"], at, done, taken)
        held["spent"] += 0 if work_room is None else int(work_weights[0]) * (done - at)
        now = set(kept["edges"])
        SPENT.went(NAMES.get(engine, str(engine)), n, at, done, len(taken), time.process_time() - clock)
        held.update(state=course.state(kept["edges"], held["state"]), energy=kept["energy"], attempted=attempted, proposed=proposed, accepted=accepted, peak=kept["peak"],
                    late_change=None if reference is None else {"contract": E.LATE_CHANGE_CONTRACT, "from_move": int(late_from), "added": sorted(now - reference), "removed": sorted(reference - now)})
        return ended, dict(stands, at=done, last=kept["last"], **({} if weighed is None else {"listed": listed + kept["taken"], "by": weighed.BY_DRAWS if over_to_draws else weighed.BY_LISTS}))

    @staticmethod
    def _counted(part: dict, shares: dict, look: int, at: int, done: int, taken: list) -> None:
        now, was = tries_of(shares, done - look), tries_of(shares, at - look)
        refused = {("add", "global"): now["add"] - was["add"], ("delete", "global"): now["delete"] - was["delete"], ("swap", "global"): now["made"] - was["made"],
                   ("add", "local"): now["near_add"] - was["near_add"], ("delete", "local"): now["near_delete"] - was["near_delete"]}
        for kind, scope, change, when in taken:
            part["counts"][f"{kind}.{scope}.{'neg' if change < 0 else 'pos' if change > 0 else 'zero'}.accepted"] += 1
            refused[(kind, scope)] -= 1
            for side in ("proposed", "accepted"):
                held = part["delta_h_log2"][side]
                held[E.delta_h_bin(change)] = held.get(E.delta_h_bin(change), 0) + 1
            if change < 0:
                part["last_decrease_move"] = when - 1
        for (kind, scope), count in refused.items():
            part["counts"][f"{kind}.{scope}.pos.rejected"] += count
        part["parts"]["moves"] += done - at


def phase_of(runner, contract: str, name: str = "engine"):
    if contract not in (EVERY_SIZE, SETTLED):
        return QuietPhase(runner, contract, name)
    from graph_scale_dynamics.services.worker import drawn_at_every_size
    return drawn_at_every_size.AtEverySize(runner, name, contract)


def in_place_of(runner, one_shot: dict | None):
    return phase_of(runner, one_shot[KEY]) if asked(one_shot) else runner


def over(name: str, contract: str = CONTRACT):
    from graph_scale_dynamics.services.worker import engine_registry as R
    from graph_scale_dynamics.services.worker import random_sources
    runner, draws = R.runner_of(name)

    def run_simulation(candidate_spec: dict, n: int, seed: int, **given) -> dict:
        return E.run_simulation(candidate_spec, n, seed, chain_runner=random_sources.runner_for(seed, phase_of(runner, contract, name), draws, name), **given)
    return run_simulation


def stands_still(envelope: dict, spec: dict, one_shot: dict) -> bool:
    from graph_scale_dynamics.scaleflow import settled
    [chain], n = envelope["sampling_checkpoint"]["chains"], int(envelope["n"])
    how = (((envelope["sampling_checkpoints"][-1].get("certificate") or {}).get("settled") or {}).get(str(one_shot["only"])) or {}).get("how")
    larger = drawn(spec, n, one_shot.get(KEY))
    if how != "quiet" or chain.get("ended") or n > LARGEST and not larger or not Q.covers(spec) or chain.get("kernel") == E.LOCAL_WALK or int(envelope["cumulative_sweeps"]) * n * 2 > (LONGEST_DRAWN if larger else LONGEST):
        return False
    lowest = settled.lowest_of(spec, n)
    if lowest is not None and float(chain["energy"]) <= lowest + settled.SAME * max(1.0, abs(lowest)):
        return False
    if one_shot.get(KEY) in (EVERY_SIZE, SETTLED) and larger:
        from graph_scale_dynamics.services.worker import drawn_at_every_size
        return drawn_at_every_size.can_move(spec, n, chain["edge_list"])
    return quiet_engines.chance(spec, n, chain["edge_list"], enough=math.inf)[0] > 0


def to_its_end(run, spec: dict, *, one_shot: dict, resume: dict | None, on_chunk=None) -> dict:
    from graph_scale_dynamics.scaleflow.one_shot import RESUME_CONTRACT, without_its_checkpoint
    given, resumed, envelope = resume, None, run(resume)
    while asked(one_shot) and one_shot.get("only") is not None and stands_still(envelope, spec, one_shot):
        ended, history = envelope["rung_terminal"], envelope["sampling_checkpoints"]
        resumed = ended.get("resumed") if resume is given else resumed
        resume = {"contract": RESUME_CONTRACT, "checkpoint": envelope["sampling_checkpoint"], "multiplier": 2 * int(ended["final_multiplier"]), "consecutive": 0, "history": history,
                  "seconds_spent": float(ended["wall_seconds"]), "attempts": max(1, int((resumed or {}).get("attempts_before") or 0) + 1),
                  "whole_envelope": {key: value for key, value in without_its_checkpoint(envelope).items() if key not in ("rung_terminal", "sampling_checkpoints", "descent", "couplings")}}
        if on_chunk is not None:
            on_chunk(resume)
        envelope = run(resume)
    if resume is not given:
        envelope["rung_terminal"].pop("resumed", None)
        envelope["rung_terminal"].update({} if resumed is None else {"resumed": resumed})
    return envelope


def there_from(rows: list[dict]) -> int:
    last = float(rows[-1]["energy"])
    held = rows[-1]
    for row in reversed(rows):
        if abs(float(row["energy"]) - last) > SAME_ENERGY * max(1.0, abs(last)):
            break
        held = row
    return int(held["move"])


def report_of(envelope: dict, spec: dict) -> dict:
    from graph_scale_dynamics.research import closed_sheets
    from graph_scale_dynamics.scaleflow import settled
    [chain], n = envelope["sampling_checkpoint"]["chains"], int(envelope["n"])
    lowest, energy, rows = settled.lowest_of(spec, n), float(chain["energy"]), chain["trajectory"]
    return {**closed_sheets.ending(n, chain["edge_list"]), "energy": energy, "above_the_lowest": None if lowest is None else round(energy - lowest, 9), "there_from_sweep": round(there_from(rows) / n, 1)}


def report(envelope: dict, spec: dict) -> dict:
    spent = SPENT.said()
    try:
        found = report_of(envelope, spec)
    except Exception as failed:  # noqa: BLE001
        found = {"error": f"{type(failed).__name__}: {failed}"[:300]}
    return {**found, "contract": REPORT_CONTRACT, "read_by": found.get("contract"), EFFORT: spent}


def said_of(envelope: dict, spec: dict | None = None, one_shot: dict | None = None) -> dict | None:
    n = int(envelope["n"])
    found = [int(point[SINCE]) for chain in envelope["sampling_checkpoint"]["chains"] for point in chain["trajectory"] if SINCE in point]
    return {"contract": (one_shot or {}).get(KEY) or CONTRACT, FROM_SWEEP: min(found) // n if found else None, **({REPORT: report(envelope, spec)} if reports(one_shot) and spec is not None else {})}


def simulate_of(name: str, one_shot: dict | None, plain=None):
    from graph_scale_dynamics.services.worker import engine_registry as R
    return over(name, one_shot[KEY]) if asked(one_shot) else plain or R.simulate_of(name)


__all__ = ["CONTRACT", "CONTRACTS", "SOONER", "without_probes_none_reads", "DRAWN", "EVERY_SIZE", "SETTLED", "drawn", "phase_of", "made_of_swaps", "in_place_of", "worth_a_change", "EFFORT", "Effort", "FROM_SWEEPS", "LOWEST_KEY", "COURSE", "NAMES", "REPORT", "REPORT_CONTRACT", "REPORT_KEY", "SPENT", "lowest_as_asked", "made_with", "report", "reports", "there_from", "KEY", "LARGEST", "LONGEST", "QuietPhase", "SAID", "SINCE", "STANDS", "asked", "FROM_SWEEP", "RECORDED", "covers", "is_quiet", "key_of", "looks", "of_limits", "over", "problems", "said_of", "shares_of", "simulate_of", "stands_still", "to_its_end", "stretch_from", "tries_a_change", "tries_of"]
