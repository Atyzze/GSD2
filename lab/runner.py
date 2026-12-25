"""One run, made the way GSD's own worker makes it (graph_scale_dynamics/services/worker/child.py) without its database.

The policy of a run is study 204's to the letter (policies.json was written out by GSD's own job_creation.one_shot_policy). What the lab adds is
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

from . import BUILD, DATA, laws
from . import cubes as C
from .film import CAMERA, FLOOR, AtTheFloor, Filmed
from graph_scale_dynamics.research import closed_sheets
from graph_scale_dynamics.engine import engine as E
from graph_scale_dynamics.scaleflow import settled
from graph_scale_dynamics.scaleflow.one_shot import StopRequested, analyze_one_shot_envelope, chain_probes, run_one_shot
from graph_scale_dynamics.services.worker import engine_registry as R
from graph_scale_dynamics.services.worker import quiet_engines, quiet_phase as P, random_sources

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


def policy_of(n: int, start: str) -> dict:
    """The one-shot policy of one start, as job_creation.of_one_start makes it."""
    whole = nodes_policy(n)
    kept = {key: value for key, value in whole.items() if key not in ("given_start", "more_given")}
    if start == "random":
        kept["given_start"], only = dict(whole["given_start"], n=n), "given"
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
        runner = P.QuietPhase(runner, contract)

    def run_simulation(candidate_spec: dict, n: int, seed: int, **given) -> dict:
        if runs_as is not None:
            given.setdefault("identity_fingerprint", runs_as)
        return E.run_simulation(candidate_spec, n, seed, chain_runner=random_sources.runner_for(seed, runner, draws, name), **given)
    return run_simulation


def simulate_with(engine: str, policy: dict, runs_as: str | None = None):
    """(simulate, policy): the engine asked for, and the policy with or without the engines that make no refused move."""
    quiet_engines.MAKERS = ALL_MAKERS
    if engine == "auto":
        return _over(best_base(), P.DRAWN, runs_as), dict(policy, quiet_phase=P.DRAWN)
    if engine == "quiet":
        quiet_engines.MAKERS = ()
        return _over(best_base(), P.SOONER, runs_as), dict(policy, quiet_phase=P.SOONER)
    if engine not in R.ENGINES:
        raise ValueError(f"no engine is named {engine}")
    if not R.ENGINES[engine].reference and not (R.cpu_runs(engine) and R._rust_available(engine)):
        raise ValueError(f"{engine} does not run on this machine")
    return _over(engine, None, runs_as), {key: value for key, value in policy.items() if key not in ("quiet_phase", "run_report")}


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
            "above": above, "reached": bool(reached), "lowest_seen": round(lowest_seen, 6), "end": name_of_the_end(law, n, reached, sheet, cube, ladders_of(n, edges) if law["k"] == 3 and not reached else None, floor), "sheet": sheet, "cubes": cube, "probes": probes, "curvature": kappa,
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
    """job: law, n, seed, start, engine, until ("floor", or "gsd" for GSD's own rule), sweeps (0: no limit), seconds (0: none). Raises Stopped, with the state to go on from, where the stop file appears."""
    n, seed = int(job["n"]), int(job["seed"])
    law, began_as = laws.as_begun(job["law"], n, state)
    spec = laws.spec(law)
    simulate, policy = simulate_with(str(job.get("engine") or "auto"), policy_of(n, str(job.get("start") or "empty")), law.get("runs_as"))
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
        held["state"] = dict(found, cpu_before=spent(), effort=P.SPENT.said(), **({"began_as": began_as} if began_as else {}))
        if CAMERA.on:
            film_the_end(held["state"], last=False)
        if tell is not None:
            told = how_it_goes(held["state"], n, floor)
            if told is not None:
                tell(told)
        FLOOR.changes, FLOOR.rows = 0, []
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


def engines_here() -> list[dict]:
    """Every engine of GSD on this machine: what it is, whether it runs, and to which size."""
    said = {"python": "Python, the reference", "rust": "Rust", "c": "C", "base_asm": "C with x86-64 assembly (SSE2)", "vector": "C with AVX-512 assembly"}
    out = []
    from graph_scale_dynamics.research import babe_draws, babe_moves, quiet_moves, sheet_moves
    base = best_base()
    lacking = sheet_moves.lacking()
    out.append({"id": "auto", "label": "GSD's own choice", "about": f"What study 204 runs: {base} for the first 1,000 sweeps, then whichever engine without refused moves fits (sheet, babe, babe-draws, or quiet).", "kind": "mix", "available": True})
    out.append({"id": "quiet", "label": "Quiet only", "about": f"{base}, then the general engine without refused moves, with the sheet and babe engines left out.", "kind": "mix", "available": True})
    for name in PLAIN:
        ready = R.ENGINES[name].reference or (R.cpu_runs(name) and R._rust_available(name))
        why = None if ready else "not built: run tools/build_rust.sh" if name == "rust" else f"needs a processor with {', '.join(R.ENGINES[name].needs)}" if not R.cpu_runs(name) else "needs a C compiler"
        out.append({"id": name, "label": {"base_asm": "Base assembly", "vector": "Vector", "c": "C", "rust": "Rust", "python": "Python"}[name], "about": f"{said[name]}. Makes every try one by one, refused ones too.", "kind": "every try", "available": bool(ready), "why": why})
    for name, module, to in (("quiet_moves", quiet_moves, quiet_moves.LARGEST), ("sheet_moves", sheet_moves, sheet_moves.LARGEST), ("babe_moves", babe_moves, babe_moves.LARGEST), ("babe_draws", babe_draws, babe_draws.LARGEST)):
        needs = getattr(module, "NEEDS", ())
        out.append({"id": name, "label": {"quiet_moves": "Quiet", "sheet_moves": "Sheet", "babe_moves": "Babe", "babe_draws": "Babe-draws"}[name], "about": f"Makes no refused move; to {to:,} nodes.", "kind": "no refused move",
                    "available": not (needs and lacking), "why": f"needs {', '.join(lacking)}" if needs and lacking else None, "part_only": True})
    return out
