from __future__ import annotations

import ctypes
import functools
from pathlib import Path

from graph_scale_dynamics.research import babe_draws as D
from graph_scale_dynamics.research import babe_moves as B
from graph_scale_dynamics.research import sheet_moves as S

CONTRACT = "gsd-babe-late-1"
SOURCE, CORE = Path(__file__).with_suffix(".c"), D.SOURCE
SMALLEST, LARGEST, FULLEST = D.SMALLEST, D.LARGEST, D.FULLEST
NEEDS, FLAGS = (*D.NEEDS, "avx512vbmi"), (*D.FLAGS, "-mavx512vbmi")
ENDED, KINDS, LOGGED, LOGGED_AS_ARRAYS, WAYS = D.ENDED, D.KINDS, D.LOGGED, D.LOGGED_AS_ARRAYS, D.WAYS
DEAR = 2.8
SAID = ("the engine that draws its moves (research/babe_draws.py) while a graph still changes quickly, and once few links are cheap to give up another way of drawing the same moves: an exchange near itself is drawn through the link in the middle of the path it closes, by a weight held for each link, "
        "which counts what the exchange costs, the squares the path would close and whether another path stands beside it. Every move has the same chance at every try as in that engine and in the quiet engine; fewer moves are drawn for each one taken. "
        "Which way draws is told by the graph alone, so a run cut anywhere goes on as the same run")


def covers(spec: dict, n: int) -> bool:
    return SMALLEST <= int(n) <= LARGEST and not S.lacking(needs=NEEDS) and B.covers(spec, min(int(n), B.LARGEST))


@functools.lru_cache(maxsize=None)
def _library() -> ctypes.CDLL:
    library = D.compiled(SOURCE, NEEDS, FLAGS, (CORE,))
    library.gsd_draws_late.argtypes, library.gsd_draws_late.restype = [], ctypes.c_int
    return library


def run(spec: dict, n: int, edges, key: int, **given) -> dict:
    library = _library()
    made = D.run(spec, n, edges, key, by=library, **given)
    late = bool(library.gsd_draws_late())
    return {**made, "contract": CONTRACT, "late": late, "dear": made["most_chance"] * (DEAR if late else 1.0)}


def told(spec: dict, n: int, edges) -> dict:
    library = _library()
    return {**D.told(spec, n, edges, by=library), "late": bool(library.gsd_draws_late())}


let_go = D.let_go

__all__ = ["CONTRACT", "DEAR", "ENDED", "FULLEST", "KINDS", "LARGEST", "LOGGED", "LOGGED_AS_ARRAYS", "NEEDS", "SAID", "SMALLEST", "WAYS", "covers", "let_go", "run", "told"]
