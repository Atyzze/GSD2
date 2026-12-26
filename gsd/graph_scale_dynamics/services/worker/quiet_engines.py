from __future__ import annotations

import json

from graph_scale_dynamics.research import babe_moves as B
from graph_scale_dynamics.research import quiet_moves as Q
from graph_scale_dynamics.research import sheet_moves as S

CONTRACT = "gsd-quiet-engines-1"
COMPARED, SECONDS_COMPARED = 24, 2.0
TOLD = ("last", "energy_change", "events", "chance_left", "taken", "ended")
MAKERS, SHEETS_TO = (S, B), 128
SAID = (f"where the sheet engine makes a law's runs (to {S.LARGEST} nodes, on a processor with AVX-512), or the babe engine does (a283415b and laws that differ from it in what a degree costs, to {B.LARGEST:,} nodes), it takes the quiet engine's place (where both can, the sheet engine to {SHEETS_TO} nodes and the babe engine above, three to four times sooner at 256), since its runs "
        f"are the same to the last bit; each run compares the two over its first {COMPARED} changes, and where they are apart, or it cannot be built here, the quiet engine makes the run and the run's record says so")
KINDS = Q.KINDS
_COMPARED: set[str] = set()
_LEFT: dict[str, str] = {}


def forget() -> None:
    _COMPARED.clear()
    _LEFT.clear()


def left() -> str | None:
    return "; ".join(_LEFT.values()) or None


def _leave(engine, why: str):
    _LEFT[engine.CONTRACT] = why
    return Q


def covers(spec: dict) -> bool:
    return Q.covers(spec)


def of(spec: dict, n: int):
    return next((engine for engine in (MAKERS if int(n) <= SHEETS_TO else MAKERS[::-1]) if engine.CONTRACT not in _LEFT and engine.covers(spec, n)), Q)


def same(one: dict, other: dict) -> bool:
    if "stopped" in (one["ended"], other["ended"]):
        return True
    told = min(len(one["log"]), len(other["log"]))
    if one["log"][:told] != other["log"][:told]:
        return False
    if one["events"] != other["events"] or one["ended"] != other["ended"]:
        return "seconds" in (one["ended"], other["ended"])
    links = [{tuple(sorted(pair)) for pair in found["edges"]} for found in (one, other)]
    return links[0] == links[1] and all(one[key] == other[key] for key in TOLD)


def run(spec: dict, n: int, edges, key: int, *, most: int, seconds: float, **given) -> dict:
    engine = of(spec, n)
    name = json.dumps([int(n), spec], sort_keys=True, default=str)
    if engine is Q or name in _COMPARED:
        return engine.run(spec, n, edges, key, most=most, seconds=seconds, **given)
    few = dict(given, most=min(int(most), COMPARED), seconds=min(float(seconds), SECONDS_COMPARED), log=True)
    known = Q.run(spec, n, edges, key, **few)
    try:
        made = engine.run(spec, n, edges, key, **few)
    except (RuntimeError, ArithmeticError, OSError) as failed:
        _leave(engine, f"{type(failed).__name__}: {failed}"[:300])
        return known
    if not same(made, known):
        _leave(engine, f"its first {COMPARED} changes were not the quiet engine's")
        return known
    _COMPARED.add(name)
    Q.let_go()
    return made


def chance(spec: dict, n: int, edges, **given) -> tuple[float | None, str]:
    engine = of(spec, n)
    try:
        return engine.chance(spec, n, edges, **given), engine.CONTRACT
    except (RuntimeError, OSError) as failed:
        if engine is Q:
            raise
        return _leave(engine, f"{type(failed).__name__}: {failed}"[:300]).chance(spec, n, edges, **given), Q.CONTRACT


__all__ = ["COMPARED", "CONTRACT", "KINDS", "MAKERS", "SAID", "SHEETS_TO", "chance", "covers", "forget", "left", "of", "run", "same"]
