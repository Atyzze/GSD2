from __future__ import annotations

import ctypes
import functools
import hashlib
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from graph_scale_dynamics.research import babe_moves as B
from graph_scale_dynamics.research import heat_bath
from graph_scale_dynamics.research import quiet_moves as Q
from graph_scale_dynamics.research import sheet_moves as S

CONTRACT = "gsd-babe-draws-1"
SOURCE = Path(__file__).with_suffix(".c")
SMALLEST, LARGEST = 2, 1 << 24
DEGREES, FULLEST = 9, 8
NEEDS, FLAGS = (*S.NEEDS, "bmi2"), (*S.FLAGS, "-mbmi2")
LOGGED, KINDS = Q.LOGGED, Q.KINDS
LOGGED_AS_ARRAYS = 1 << 22
ENDED = (*Q.ENDED, "room")
WRONG = -2
WAYS = ("paths", "far_pairs", "bare_links", "squares", "crowds", "walks", "far_adds", "deletes", "single_tries", "whole_lists")
SAID = ("the law of motion of a283415b (babe) and of laws that differ from it in what a node's degree costs only, move by move, with random numbers of its own: a run is not the quiet engine's run, but every move has the same chance at every try. "
        "Pairs of links far from each other are drawn by what each costs alone; the exchanges that are cheaper than that are found by walking a path of five links, are drawn at least as often as they are taken and refused for the rest. "
        "Nothing is held for a pair, so a change costs the same at any number of nodes")
_USED: list[ctypes.CDLL] = []
_WHOLE, _REAL, _LONG = (np.ctypeslib.ndpointer(kind, flags="C") for kind in (np.int32, np.float64, np.int64))


def covers(spec: dict, n: int) -> bool:
    return SMALLEST <= int(n) <= LARGEST and not S.lacking(needs=NEEDS) and B.covers(spec, min(int(n), B.LARGEST))


def compiled(source: Path, needs: tuple = NEEDS, flags: tuple = FLAGS, beside: tuple = ()) -> ctypes.CDLL:
    if S.lacking(needs=needs):
        raise RuntimeError(f"this engine needs a processor with {', '.join(S.lacking(needs=needs))}, which this one has not")
    read = b"".join(path.read_bytes() for path in (source, *beside))
    built = heat_bath.BUILT / f"libgsd_{source.stem}-{hashlib.sha256(read + ' '.join(flags).encode()).hexdigest()[:16]}.so"
    if not built.is_file():
        compiler = shutil.which(os.environ.get("CC") or "cc") or shutil.which("gcc")
        if compiler is None:
            raise RuntimeError("this engine needs a C compiler, and this machine has none")
        built.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=built.parent) as scratch:
            made = Path(scratch) / built.name
            done = subprocess.run([compiler, *flags, "-o", str(made), str(source), "-lm"], capture_output=True, text=True)
            if done.returncode != 0:
                raise RuntimeError(f"this engine did not compile: {done.stderr.strip()[:2000]}")
            made.replace(built)
    library, whole, real, long, at = ctypes.CDLL(str(built)), ctypes.c_int, ctypes.c_double, ctypes.c_int64, ctypes.POINTER
    graph = [whole, whole, _WHOLE, _REAL, real, real, whole, _REAL]
    library.gsd_draws_let_go.argtypes, library.gsd_draws_let_go.restype = [], None
    library.gsd_draws_one_by_one.argtypes, library.gsd_draws_one_by_one.restype = [whole], None
    library.gsd_draws_run.argtypes = [*graph, ctypes.c_uint64, whole, real, long, whole, real, ctypes.c_char_p, whole, _REAL, _REAL, ctypes.c_void_p, ctypes.c_void_p, _WHOLE, at(whole), at(real), at(real), at(long), at(real), _LONG, _LONG, at(whole)]
    library.gsd_draws_told.argtypes, library.gsd_draws_told.restype = [*graph, long, _WHOLE, _REAL, at(real)], long
    _USED.append(library)
    return library


@functools.lru_cache(maxsize=None)
def _library() -> ctypes.CDLL:
    return compiled(SOURCE)


def _given(spec: dict, n: int, edges, known: bool = False) -> list:
    if not (2 <= int(n) <= LARGEST and B.covers(spec, min(int(n), B.LARGEST))):
        raise ValueError(f"this engine does not make this law's runs at {int(n):,} nodes")
    links = np.ascontiguousarray(np.asarray(edges, dtype=np.int32).reshape(-1, 2))
    if len(links) and not known:
        names = np.sort(links, axis=1).astype(np.int64)
        names = names[:, 0] * int(n) + names[:, 1]
        if links.min() < 0 or links.max() >= int(n) or (links[:, 0] == links[:, 1]).any() or len(np.unique(names)) != len(names):
            raise ValueError("the edges name a pair twice, a loop or a node that is not there")
    _n, _m, _links, coupling, step, _size = heat_bath._graph(spec, 2 * DEGREES, [], LARGEST)
    dynamics = spec["dynamics"]
    mix = np.array([float(dynamics["move_mix"].get(kind) or 0.0) for kind in ("add", "delete", "swap")])
    return [int(n), len(links), links.reshape(-1) if len(links) else np.zeros(2, dtype=np.int32), np.ascontiguousarray(step[:DEGREES]), float(coupling[heat_bath.OF_THE_GRAPH.index("edge_count")]), float(dynamics.get("beta") or 0.0),
            int(bool(dynamics.get("zero_temperature"))), mix / mix.sum()]


def let_go() -> None:
    for library in _USED:
        library.gsd_draws_let_go()


def run(spec: dict, n: int, edges, key: int, *, moves_to: float, last: float = 0.0, most: int = heat_bath.NO_LIMIT, cap: float | None = None, most_edges: int | None = None, seconds: float = heat_bath.FOREVER, stop_file=None, marks=(),
        log: bool | str = False, check: bool = False, one_by_one: bool = False, known: bool = False, by: ctypes.CDLL | None = None) -> dict:
    if log and most > (LOGGED_AS_ARRAYS if log == "arrays" else LOGGED):
        raise ValueError(f"a run says its changes one by one up to {LOGGED:,} at a time, and to {LOGGED_AS_ARRAYS:,} as arrays")
    held = min(int(n) * (int(n) - 1) // 2, int(n) * FULLEST // 2, int(n) * FULLEST if cap is None else int(float(cap) * n / 2)) if most_edges is None else int(most_edges)
    asked = np.array([float(mark) for mark in marks] or [0.0])
    seen, out = np.full(2 * len(asked), np.nan), np.empty(8 * int(n) + 16, dtype=np.int32)
    kinds, ways = np.zeros(len(KINDS), dtype=np.int64), np.zeros(2 * len(WAYS), dtype=np.int64)
    count, why, events, at, change, bound = ctypes.c_int(), ctypes.c_int(), ctypes.c_int64(), ctypes.c_double(float(last)), ctypes.c_double(), ctypes.c_double()
    who, what = (np.zeros(5 * int(most) + 5, dtype=np.int32), np.zeros(2 * int(most) + 2)) if log else (None, None)
    library = by or _library()
    library.gsd_draws_one_by_one(int(one_by_one))
    library.gsd_draws_run(*_given(spec, n, edges, known), int(key) & (1 << 64) - 1, int(check), float(moves_to), int(most), held, float(seconds), None if stop_file is None else os.fsencode(str(stop_file)), len(marks), asked, seen,
                             None if who is None else who.ctypes.data, None if what is None else what.ctypes.data, out, *(ctypes.byref(one) for one in (count, at, change, events, bound)), kinds, ways, ctypes.byref(why))
    if why.value == WRONG:
        raise ArithmeticError("what is held after a change is not what is counted afresh")
    made = events.value
    whole = {"contract": CONTRACT, "edges": out[:2 * count.value].reshape(-1, 2).copy(), "last": at.value, "energy_change": change.value, "events": made, "most_chance": bound.value, "taken": dict(zip(KINDS, kinds.tolist(), strict=True)),
             "ended": ENDED[why.value], "drawn": dict(zip(WAYS, ways[:len(WAYS)].tolist(), strict=True)), "kept": dict(zip(WAYS, ways[len(WAYS):].tolist(), strict=True)),
             "seen": [{"moves": mark, "edges": int(m), "energy_change": e} for mark, (m, e) in zip(asked.tolist(), seen.reshape(-1, 2).tolist(), strict=True) if len(marks) and m == m]}
    if log == "arrays":
        whole["arrays"] = (what[:2 * made:2].copy(), what[1:2 * made:2].copy(), who[:5 * made:5].copy())
        whole["who"] = who[:5 * made].reshape(-1, 5)
    elif log:
        whole["log"] = list(zip(what[:2 * made:2].tolist(), what[1:2 * made:2].tolist(), map(tuple, who[:5 * made].reshape(-1, 5).tolist()), strict=True))
    return whole


def told(spec: dict, n: int, edges, by: ctypes.CDLL | None = None) -> dict:
    library, given, bound = by or _library(), _given(spec, n, edges), ctypes.c_double()
    count = library.gsd_draws_told(*given, 0, np.zeros(5, dtype=np.int32), np.zeros(2), ctypes.byref(bound))
    if count < 0:
        raise ValueError("a node of this graph has more links than this engine holds" if count == -1 else "a move would be taken more often than it is drawn")
    who, what = np.zeros(5 * count + 5, dtype=np.int32), np.zeros(2 * count + 2)
    library.gsd_draws_told(*given, count, who, what, ctypes.byref(bound))
    moves: dict = {}
    for (kind, a, b, c, d), (price, chance) in zip(who[:5 * count].reshape(-1, 5).tolist(), what[:2 * count].reshape(-1, 2).tolist(), strict=True):
        name = min((a, b, c, d), (b, a, d, c), (c, d, a, b), (d, c, b, a)) if KINDS[kind] == "swapped" else (min(a, b), max(a, b))
        was = moves.get((KINDS[kind], *name))
        moves[(KINDS[kind], *name)] = (price, chance + (was[1] if was else 0.0))
    return {"moves": moves, "most_chance": bound.value}


__all__ = ["CONTRACT", "ENDED", "FULLEST", "KINDS", "LARGEST", "LOGGED", "NEEDS", "SAID", "SMALLEST", "WAYS", "compiled", "covers", "let_go", "run", "told"]
