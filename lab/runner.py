"""One run, made the way GSD's own worker makes it (graph_scale_dynamics/services/worker/child.py) without its database.

The policy of a run is study 204's (policies.json was written out by GSD's own job_creation.one_shot_policy), but for the engines: the lab uses GSD's newest setting for them,
gsd-quiet-phase-5, which makes a run without its refused moves from the first move on wherever its fastest engines cover the law. What the lab adds is
when a run ends: on the move that reaches the lowest energy of its law, or, if asked, until GSD's own rule calls it settled, or to a limit in
sweeps or seconds. A result says which of these it was.
"""
from __future__ import annotations

import json
import math
import os
import threading
import time
from pathlib import Path

from . import BUILD, DATA, laws, pieces
from . import cubes as C
from .film import CAMERA, FLOOR, AtTheFloor, Filmed, FromTheFirstMove
from graph_scale_dynamics.research import closed_sheets
from graph_scale_dynamics.engine import engine as E
from graph_scale_dynamics.scaleflow import settled
from graph_scale_dynamics.scaleflow.one_shot import StopRequested, analyze_one_shot_envelope, chain_probes, run_one_shot
from graph_scale_dynamics.services.worker import engine_registry as R
from graph_scale_dynamics.measurements import random_starts
from graph_scale_dynamics.services.worker import drawn_at_every_size, quiet_engines, quiet_phase as P, random_sources

POLICIES = {int(n): policy for n, policy in json.loads(Path(__file__).with_name("policies.json").read_text(encoding="utf-8")).items()}
BASE_SWEEPS = 250
ALL_MAKERS = quiet_engines.MAKERS
PLAIN = ("vector", "base_asm", "c", "rust", "python")
STARTS = ("empty", "random", "square", "triangular", "cubic", "bcc", "fcc", "tesseract")
PROBES = ("d_s", "d_V", "d_B", "d_w")
SAME = 1e-6
KEPT_POINTS = 90


def nodes_policy(n: int) -> dict:
    return POLICIES[n if n in POLICIES else min(POLICIES, key=lambda size: abs(math.log(size / n)))]


def policy_of(n: int, start: str, degree: float | None = None) -> dict:
    """The one-shot policy of one start, as job_creation.of_one_start makes it. degree: the mean degree of a random one, where it is not the policy's."""
    whole = nodes_policy(n)
    kept = {key: value for key, value in whole.items() if key not in ("given_start", "more_given")}
    if start == "random":
        kept["given_start"], only = dict(whole["given_start"], n=n, **({"family": random_starts.family(degree)} if degree else {})), "given"
    elif start == "empty":
        only = "empty"
    else:
        kept["more_given"], only = [dict(given) for given in whole["more_given"] if given["name"] == start], start
        if not kept["more_given"]:
            raise ValueError(f"no start is named {start}")
    return dict(kept, only=only)


def best_base() -> str:
    return next(name for name in ("vector", "base_asm", "c", "rust", "python") if R.ENGINES[name].reference or (R.cpu_runs(name) and R._rust_available(name)))


def _over(name: str, contract: str | None, runs_as: str | None = None):
    """GSD's own way to run an engine (quiet_phase.over, engine_registry.simulate_of), with the camera between. A law whose beta follows N runs under its own name (`runs_as`), from which GSD takes its random numbers."""
    runner, draws = R.runner_of(name)
    runner = Filmed(runner)
    if contract is not None:
        runner = FromTheFirstMove(runner, name, contract) if contract == P.SETTLED else P.QuietPhase(runner, contract, name)

    def run_simulation(candidate_spec: dict, n: int, seed: int, **given) -> dict:
        if runs_as is not None:
            given.setdefault("identity_fingerprint", runs_as)
        return E.run_simulation(candidate_spec, n, seed, chain_runner=random_sources.runner_for(seed, runner, draws, name), **given)
    return run_simulation


def simulate_with(engine: str, policy: dict, runs_as: str | None = None):
    """(simulate, policy): the engine asked for, and the policy with or without the engines that make no refused move."""
    quiet_engines.MAKERS = ALL_MAKERS
    if engine == "auto":
        return _over(best_base(), P.SETTLED, runs_as), dict(policy, quiet_phase=P.SETTLED)
    if engine == "quiet":
        quiet_engines.MAKERS = ()
        return _over(best_base(), P.SOONER, runs_as), dict(policy, quiet_phase=P.SOONER)
    if engine not in R.ENGINES:
        raise ValueError(f"no engine is named {engine}")
    if not R.ENGINES[engine].reference and not (R.cpu_runs(engine) and R._rust_available(engine)):
        raise ValueError(f"{engine} does not run on this machine")
    return _over(engine, None, runs_as), {key: value for key, value in policy.items() if key not in ("quiet_phase", "run_report")}


def goes_on(state: dict, spec: dict, n: int) -> dict:
    """A run saved by a lab before build 7 stood under GSD's third setting. It goes on from the same graph and the same move, with the engines runs begin with now.
    Every engine makes every move at the same chance a try, so what a run may turn into is not touched by where it changes over."""
    from copy import copy
    if state.get("setting") == P.SETTLED or not drawn_at_every_size.covers(spec, n):
        return state
    [chain] = state["checkpoint"]["chains"]
    rows = chain["trajectory"]
    stands = rows[-1].get(P.STANDS) if rows else None
    if stands is None:
        return state
    by = drawn_at_every_size.DRAWS if stands.get("by") == "draws" else drawn_at_every_size.LISTS
    now = copy(state)
    now["checkpoint"] = dict(state["checkpoint"], chains=[dict(chain, trajectory=[*rows[:-1], {**rows[-1], P.STANDS: {**stands, drawn_at_every_size.BY: by, "weighed": int(stands["at"]), "changes": 0}}])])
    return now


def ended_there(state: dict | None, end: AtTheFloor, n: int) -> dict:
    """The state of a run at the move that reached the floor: what GSD last saved, and what came since."""
    from copy import copy
    [chain] = (state or {"checkpoint": {"chains": [{"trajectory": [], "accepted": {}}]}})["checkpoint"]["chains"]
    rows = [dict(row) for row in chain["trajectory"]]
    since = rows[-1]["move"] if rows else -1
    rows += [row for row in FLOOR.rows if since < row["move"] < end.moves - 1]
    rows.append({"move": max(0, end.moves - 1), "energy": end.energy, "mean_degree": 2.0 * len(end.edges) / n})
    accepted = dict(chain.get("accepted") or {})
    accepted["swap"] = int(accepted.get("swap") or 0) + FLOOR.changes  # only the sum of the three is kept with a result
    whole = copy(state) if state else {}
    whole["checkpoint"] = dict((state or {}).get("checkpoint") or {}, chains=[dict(chain, edge_list=[list(pair) for pair in end.edges], energy=end.energy, trajectory=rows, accepted=accepted)])
    return whole


def how_it_goes(state: dict, n: int, floor: float | None) -> dict | None:
    """What the page is told of a run that is not at its end yet."""
    [chain] = state["checkpoint"]["chains"]
    rows = chain["trajectory"]
    if not rows:
        return None
    energy = float(chain["energy"]) / n
    return {"sweeps": round((int(rows[-1]["move"]) + 1) / n), "energy_a_node": round(energy, 6), "floor_a_node": floor, "above": None if floor is None else round(energy - floor, 6), "mean_degree": round(2 * len(chain["edge_list"]) / n, 3),
            "changes": sum(int((chain.get("accepted") or {}).get(kind) or 0) for kind in ("add", "delete", "swap")), "cpu": round(float(state.get("cpu_before") or 0.0), 1), "curve": thinned(rows, n)}


def in_doublings(sweeps: int) -> int:
    """GSD lengthens a run by doubling it from 250 sweeps, so a limit is the last of those lengths at or under the one asked for."""
    return 0 if sweeps <= 0 else BASE_SWEEPS * 2 ** max(0, (max(sweeps, BASE_SWEEPS) // BASE_SWEEPS).bit_length() - 1)


def points_for(n: int) -> int:
    """How many looks a stretch keeps. GSD keeps 240; the graph a run ends in is the same with fewer, and large runs spend most of their time on them."""
    return 240 if n <= 256 else 60 if n <= 1024 else 24


def thinned(rows: list[dict], n: int) -> list[list[float]]:
    out, wanted = [], 1.0
    last = len(rows) - 1
    step = max(1.02, (max(2.0, rows[-1]["move"] / n) / 1.0) ** (1.0 / KEPT_POINTS)) if rows else 2.0
    for at, row in enumerate(rows):
        sweep = (int(row["move"]) + 1) / n
        if sweep >= wanted or at == last:
            out.append([round(sweep, 2), round(float(row["energy"]) / n, 5), round(float(row["mean_degree"]), 4)])
            wanted = max(wanted, sweep) * step
    return out


def name_of_the_end(law: dict, n: int, reached: bool, sheet: dict, cube: dict | None, near: str | None = None, floor: float | None = 0.0) -> str:
    """One short word for how a run ended, so a hundred of them can be counted. Where no floor is known for the law, what it settled as is read all the same."""
    if not reached and (floor is not None or near):
        return near or "above the floor"
    where = "settled" if floor is None else "floor"
    if cube is not None and law["k"] == 6 and (floor is not None or cube.get("space")):
        return cube.get("space") or "floor, no 3D space"
    if sheet.get("closed") is None:
        return f"{where}, sheet not read"
    if not sheet["closed"]:
        return f"{where}, no closed sheet"
    if law["k"] == 3 and all(one.get("nodes") == 8 for one in sheet["sheets"]):
        return "cube" if n == 8 else f"{n // 8} cubes"
    names: dict[str, int] = {}
    for one in sheet["sheets"]:
        side = "" if one["euler"] in (2, 1, 0) else ", one-sided" if not one["left_stays_left"] else ", two-sided"
        name = one["name"] if one["euler"] in (2, 1, 0) else f"\u03c7 = \u2212{-one['euler']}{side}"
        names[name] = names.get(name, 0) + 1
    rest = int(sheet["pieces"]) - len(sheet["sheets"])
    if len(names) == 1:
        [(name, count)] = names.items()
        count += rest
        many = {"torus": "tori", "Klein bottle": "Klein bottles", "sphere": "spheres", "projective plane": "projective planes"}
        return name if count == 1 else f"{count} {many.get(name, name)}"
    return " + ".join(f"{count}\u00d7 {name}" if count > 1 else name for name, count in sorted(names.items())) + (f" + {rest} more" if rest else "")


def ladders_of(n: int, edges) -> str | None:
    """What the degree-3 law makes most: closed ladders. Every link lies in one square or two there, a rail in one and a rung in two; a cube is the shortest that closes on all sides."""
    adj = C._near(n, edges)
    if any(len(near) != 3 for near in adj):
        return None
    on = {}
    for a, b, c, d in C.squares_of(adj).values():
        for link in (C._pair(a, b), C._pair(b, c), C._pair(c, d), C._pair(d, a)):
            on[link] = on.get(link, 0) + 1
    if any(on.get(C._pair(u, v)) not in (1, 2) for u, v in edges):
        return None
    cubes = sum(all(on[C._pair(node, other)] == 2 for other in near) for node, near in enumerate(adj)) // 8
    return "closed ladders" if not cubes else "ladders and cubes"


def read_probes(found: dict) -> dict:
    out = {}
    for probe in PROBES:
        block = found.get(probe) or {}
        value = block.get("value") if "value" in block else block.get({"d_V": "d_V_window"}.get(probe, probe))
        good = bool(block.get("valid")) and isinstance(value, (int, float))
        out[probe] = {"valid": good, "value": round(float(value), 4) if good else None, "se": round(float(block["se"]), 4) if good and isinstance(block.get("se"), (int, float)) else None,
                      "refusal": None if good else block.get("refusal")}
    return out


def curvature_of(n: int, edges) -> float | None:
    """The mean over links of GSD's curvature probe (Ollivier-Ricci); below nothing bends like a saddle, above nothing like a ball."""
    from graph_scale_dynamics.measurements.curvature_probe import read
    try:
        found = read(n, edges)
    except (ValueError, ZeroDivisionError):
        return None
    value = found.get("kappa") if isinstance(found.get("kappa"), (int, float)) else found.get("mean")
    return round(float(value), 4) if isinstance(value, (int, float)) else None


def result_of(job: dict, law: dict, spec: dict, policy: dict, *, envelope: dict | None, state: dict | None, reason: str, cpu: float) -> dict:
    n, seed = int(job["n"]), int(job["seed"])
    checkpoint = envelope["sampling_checkpoint"] if envelope is not None else state["checkpoint"]
    [chain] = checkpoint["chains"]
    edges = [(int(u), int(v)) for u, v in chain["edge_list"]]
    energy, rows = float(chain["energy"]), chain["trajectory"]
    sweeps = int(checkpoint.get("cumulative_sweeps") or 0) if envelope is not None else round((int(rows[-1]["move"]) + 1) / n) if rows else 0
    with P.lowest_as_asked(policy):
        floor = settled.lowest_of(spec, n)
    above = None if floor is None else round(energy - floor, 6)
    reached = above is not None and above < SAME * max(1.0, abs(floor))
    begun = time.process_time()
    sheet = closed_sheets.ending(n, edges)
    if reached and sheet.get("closed") is None and len(edges) <= 3 * n:
        found = closed_sheets.pieces(n, edges)
        sheet = {"closed": all(one["sheet"] for one in found), "pieces": len(found), "sheets": [{"nodes": one["nodes"], **(one["sheet"] or {})} for one in found[:8]], "words": closed_sheets.words_of([one["sheet"] for one in found])}
    cube = C.read(n, edges) if law["k"] == 6 else None
    kappa = curvature_of(n, edges)
    if envelope is not None:
        metrics, _curves = analyze_one_shot_envelope(envelope, seed=seed)
        own = metrics if policy["only"] == "empty" else (metrics.get("chain_probes") or {}).get(policy["only"]) or metrics
        probes = read_probes(own)
        terminal = envelope["rung_terminal"]
        reason, classed = terminal["reason"], terminal["classification"]
        how = (((envelope["sampling_checkpoints"][-1].get("certificate") or {}).get("settled") or {}).get(policy["only"]) or {}).get("how")
    else:
        probes, classed, how = read_probes(chain_probes(n, edges, seed=seed)), None, None
    probing = time.process_time() - begun
    degrees = [0] * n
    for u, v in edges:
        degrees[u] += 1
        degrees[v] += 1
    said = P.SPENT.said()
    engines = {name.split(",")[0].removeprefix("gsd-"): row for name, row in said["quiet"].items()}
    lowest_seen = min([energy, *(float(row["energy"]) for row in rows)]) / n
    return {"reason": reason, "classed": classed, "settled_how": how, "sweeps": sweeps, "energy": energy, "energy_a_node": round(energy / n, 6), "floor_a_node": None if floor is None else round(floor / n, 6),
            "above": above, "reached": bool(reached), "lowest_seen": round(lowest_seen, 6), "end": name_of_the_end(law, n, reached, sheet, cube, ladders_of(n, edges) if law["k"] == 3 and not reached else None, floor), "sheet": sheet, "made_of": pieces.of(n, edges) if sheet.get("closed") else None, "cubes": cube, "probes": probes, "curvature": kappa,
            "edges": len(edges), "mean_degree": round(2 * len(edges) / n, 4), "right_degree": None if law["k"] is None else round(sum(d == int(law["k"]) for d in degrees) / n, 4),
            "pieces": sheet.get("pieces") or _pieces(n, edges), "changes": sum(int((chain.get("accepted") or {}).get(kind) or 0) for kind in ("add", "delete", "swap")),
            "cpu_run": round(cpu, 3), "cpu_probes": round(probing, 3), "by_engine": engines, "left_out": said.get("left_out"), "lab_build": BUILD, "curve": thinned(rows, n)}, edges


def _pieces(n: int, edges) -> int:
    root = list(range(n))

    def top(x):
        while root[x] != x:
            root[x] = root[root[x]]
            x = root[x]
        return x
    for u, v in edges:
        root[top(u)] = top(v)
    return sum(top(x) == x for x in range(n))


class Stopped(Exception):
    def __init__(self, state):
        super().__init__("stopped")
        self.state = state


LAST_MOVE = 2 ** 52  # as far as GSD's engines count moves exactly: 7e13 sweeps at N=64, 1e12 at N=4096


def to_the_floor(go, spec: dict, policy: dict, *, resume: dict | None, on_chunk) -> dict:
    """GSD's quiet_phase.to_its_end, but for when it goes on: whenever the graph stands above the lowest energy of its law, also where GSD's own rule calls a flat stretch of energy the end ("level")."""
    from graph_scale_dynamics.scaleflow.one_shot import RESUME_CONTRACT, without_its_checkpoint

    def goes_on(envelope: dict) -> bool:
        [chain], n, ended = envelope["sampling_checkpoint"]["chains"], int(envelope["n"]), envelope["rung_terminal"]
        if chain.get("ended") or ended["reason"] not in ("completed", "frozen") or int(envelope["cumulative_sweeps"]) * n * 2 > P.LONGEST:
            return False
        lowest = settled.lowest_of(spec, n)
        if lowest is None:
            return P.asked(policy) and P.stands_still(envelope, spec, policy)
        return float(chain["energy"]) > lowest + settled.SAME * max(1.0, abs(lowest))
    envelope = go(resume)
    while goes_on(envelope):
        resume = {"contract": RESUME_CONTRACT, "checkpoint": envelope["sampling_checkpoint"], "multiplier": 2 * int(envelope["rung_terminal"]["final_multiplier"]), "consecutive": 0, "history": envelope["sampling_checkpoints"],
                  "seconds_spent": float(envelope["rung_terminal"]["wall_seconds"]), "attempts": 1,
                  "whole_envelope": {key: value for key, value in without_its_checkpoint(envelope).items() if key not in ("rung_terminal", "sampling_checkpoints", "descent", "couplings")}}
        on_chunk(resume)
        envelope = go(resume)
    return envelope


def run(job: dict, *, tell=None, looks=None, stop_file: Path | str | None = None, state: dict | None = None) -> tuple[dict, list]:
    """job: law, n, seed, start, degree (of a random start), engine, until ("floor", or "gsd" for GSD's own rule), sweeps (0: no limit), seconds (0: none). Raises Stopped, with the state to go on from, where the stop file appears."""
    n, seed = int(job["n"]), int(job["seed"])
    law, began_as = laws.as_begun(job["law"], n, state)
    spec = laws.spec(law)
    simulate, policy = simulate_with(str(job.get("engine") or "auto"), policy_of(n, str(job.get("start") or "empty"), job.get("degree")), law.get("runs_as"))
    if state is not None and policy.get("quiet_phase") == P.SETTLED:
        state = goes_on(state, spec, n)
    sweeps, seconds = in_doublings(int(job.get("sweeps") or 0)), float(job.get("seconds") or 0)
    policy["probe_share_along"] = 0.0
    P.LONGEST, P.LONGEST_DRAWN = (sweeps * n, sweeps * n) if sweeps else (LAST_MOVE, LAST_MOVE)
    if sweeps:
        policy["max_sweeps_multiplier"] = sweeps // BASE_SWEEPS
    stop = Path(stop_file) if stop_file else DATA / "tmp" / f"run-{os.getpid()}.stop"
    stop.parent.mkdir(parents=True, exist_ok=True)
    held, late = {"state": state}, {"now": False}
    before = float((state or {}).get("cpu_before") or 0.0)
    P.SPENT.begin((state or {}).get("effort"))
    cpu, wall = time.process_time(), time.monotonic()

    def spent() -> float:
        return before + time.process_time() - cpu

    def on_chunk(found: dict) -> None:
        held["state"] = dict(found, cpu_before=spent(), effort=P.SPENT.said(), setting=policy.get("quiet_phase"), **({"began_as": began_as} if began_as else {}))
        if CAMERA.on:
            film_the_end(held["state"], last=False)
        if tell is not None:
            told = how_it_goes(held["state"], n, floor)
            if told is not None:
                tell(told)
        FLOOR.saved()
        energy = float(found["checkpoint"]["chains"][0]["energy"])
        if FLOOR.met(energy):  # by an engine that is not looked at move by move
            [chain] = found["checkpoint"]["chains"]
            raise AtTheFloor(int(chain["trajectory"][-1]["move"]) + 1 if chain["trajectory"] else 1, [tuple(pair) for pair in chain["edge_list"]], energy)

    def film_the_end(found: dict, last: bool = True) -> None:
        [chain] = found["checkpoint"]["chains"]
        rows = chain["trajectory"]
        if rows:
            CAMERA.shot(int(rows[-1]["move"]) + 1, chain["edge_list"], float(chain["energy"]), last=last)

    def out_of_time() -> None:
        late["now"] = True
        stop.touch()
    watch = None
    if seconds:
        watch = threading.Timer(max(0.05, seconds - before), out_of_time)
        watch.daemon = True
        watch.start()
    points = int(job.get("points") or points_for(n))
    if job.get("film"):
        CAMERA.roll(n=n, law=law, path=Path(job["film"]), watched=Path(job["watched"]) if job.get("watched") else None, now=Path(job["now"]) if job.get("now") else None)
        CAMERA.teller = looks

    def go(found: dict | None) -> dict:
        return run_one_shot(spec, n, seed, one_shot=policy, record_points=points, simulate=simulate, resume=found, on_chunk=on_chunk, stop_file=str(stop))
    try:
        with P.lowest_as_asked(policy):
            lowest = settled.lowest_of(spec, n)
            floor = None if lowest is None else round(lowest / n, 6)
            FLOOR.set(None if job.get("until") == "gsd" else lowest, spec)
            envelope = P.to_its_end(go, spec, one_shot=policy, resume=state, on_chunk=on_chunk) if job.get("until") == "gsd" else to_the_floor(go, spec, policy, resume=state, on_chunk=on_chunk)
        film_the_end({"checkpoint": envelope["sampling_checkpoint"]})
        made = result_of(job, law, spec, policy, envelope=envelope, state=None, reason="", cpu=spent())
    except AtTheFloor as end:
        FLOOR.level = None
        there = ended_there(held["state"], end, n)
        film_the_end(there)
        made = result_of(job, law, spec, policy, envelope=None, state=there, reason="on the floor", cpu=spent())
    except StopRequested:
        if not late["now"]:
            raise Stopped(held["state"]) from None
        if held["state"] is None:
            raise RuntimeError("the time given ended before the first stretch of the run") from None
        film_the_end(held["state"])
        made = result_of(job, law, spec, policy, envelope=None, state=held["state"], reason="out of time", cpu=spent())
    finally:
        FLOOR.set(None)
        CAMERA.cut()
        if watch is not None:
            watch.cancel()
        if late["now"]:
            stop.unlink(missing_ok=True)
    made[0]["wall"] = round(time.monotonic() - wall, 3)
    return made


# the engines that skip refused moves, by the names the page has for them: written in, best for, weak at
SKIPPING = {
    "sheet_moves": ("Sheet", "C with AVX-512 instructions, on top of Quiet's C", "small graphs, to about 128 nodes, and the more so the less they still change", "larger graphs: it looks at the whole graph again after every change"),
    "babe_moves": ("Tally", "C with AVX-512 instructions, on top of Quiet's C", "being the safety net: on a graph of a few hundred nodes that hardly changes any more it never tries in vain, so its speed is steady where the Sampler's is not", "graphs that still change, and laws other than squares 6 to overlap 1"),
    "sampler": ("Sampler", "C with AVX-512 instructions", "graphs from about 256 nodes up, however large", "small graphs that hardly change any more, where it tries many moves for each it takes; and laws other than squares 6 to overlap 1"),
    "quiet_moves": ("Quiet", "plain C", "laws and processors the others cannot run; the first changes of every run of Sheet and Tally are compared with its own", "speed: it is the slowest of the four, and more so the larger the graph"),
}
EVERY_MOVE = {
    "vector": ("Vector", "C, with its 12 inner loops in AVX-512 assembly", "the first sweeps of a run, on a processor with AVX-512"),
    "base_asm": ("Base assembly", "the C of Vector, with its 12 inner loops in SSE2 assembly", "the same on any other x86-64 processor"),
    "c": ("C", "C", "any processor"),
    "rust": ("Rust", "Rust", "checking the others: it is written apart from them"),
    "python": ("Python", "Python", "saying what every engine has to do: the reference, and by far the slowest"),
}


def skipping() -> dict:
    """The engines that make no refused move. The sampler is the newest of the two GSD has, where the processor has its instructions."""
    from graph_scale_dynamics.research import babe_draws, babe_late, babe_moves, quiet_moves, sheet_moves
    return {"quiet_moves": quiet_moves, "sheet_moves": sheet_moves, "babe_moves": babe_moves, "sampler": babe_draws if sheet_moves.lacking(needs=babe_late.NEEDS) else babe_late}


def engines_here() -> list[dict]:
    """Every engine of GSD on this machine: what it is made of, what it is good and bad at, whether it runs, and to which size."""
    from graph_scale_dynamics.research import sheet_moves
    base, modules = EVERY_MOVE[best_base()][0], skipping()
    held = {name: sheet_moves.lacking(needs=getattr(module, "NEEDS", ())) if getattr(module, "NEEDS", ()) else () for name, module in modules.items()}
    then = "Sheet or Quiet" if not held["sheet_moves"] else "Quiet"
    first = f"{base} makes the first 1,000 sweeps, then {then} goes on without the refused moves"
    out = [{"id": "auto", "label": "The fastest engines", "kind": "mix", "available": True,
            "about": f"{first}." if held["sampler"] else f"No refused move from the first one on: the Sampler, and Sheet or Tally where it would try too often in vain. For laws and temperatures the Sampler does not take, {first}."},
           {"id": "quiet", "label": "Quiet only", "about": f"{base} makes the first 1,000 sweeps, then Quiet goes on alone. Much slower; to check the others by.", "kind": "mix", "available": True}]
    for name, (label, written, best) in EVERY_MOVE.items():
        ready = R.ENGINES[name].reference or (R.cpu_runs(name) and R._rust_available(name))
        why = None if ready else "not built: run tools/build_rust.sh" if name == "rust" else f"needs a processor with {', '.join(R.ENGINES[name].needs)}" if not R.cpu_runs(name) else "needs a C compiler"
        out.append({"id": name, "label": label, "about": "Makes every try one by one, the refused ones too.", "written": written, "best": best, "weak": "graphs that hardly change any more: nearly every try is refused", "kind": "every try", "available": bool(ready), "why": why})
    for name, (label, written, best, weak) in SKIPPING.items():
        lacks = held[name]
        out.append({"id": name, "label": label, "about": "Skips the refused moves.", "written": written, "best": best, "weak": weak, "to": int(modules[name].LARGEST), "kind": "no refused move",
                    "available": not lacks, "why": f"needs a processor with {', '.join(lacks)}" if lacks else None, "part_only": True})
    return out
