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

from graph_scale_dynamics.research import heat_bath

CONTRACT = "gsd-quiet-moves-2"
SOURCE = Path(__file__).with_suffix(".c")
LARGEST = 4096
LEFT_OUT = 1e-13
LOGGED = 1 << 16
FLAGS = ("-O3", "-fPIC", "-shared", "-std=gnu11", "-ffp-contract=off")
ENDED = ("target", "events", "mean_degree_cap", "seconds", "at_rest", "stopped")
KINDS = ("added", "deleted", "swapped", "added_nearby", "deleted_nearby")
SAID = ("the engine's own law of motion with no refused move made: every move the graph can take is held with its chance of being asked for and taken, how many tries are refused before the next one is drawn "
        "from their sum, and one of them is then taken. After it only the moves near it are weighed again. It draws other random numbers than the engines, so its runs are no runs of theirs. A move whose chance "
        "of being taken once it is asked for is under one in ten trillion is left out. Its random numbers are a counter's, read at the move the last change was made, and a move is picked by its name and not by "
        "its place in a list: so a run cut anywhere and taken up from its graph, its key and its last change is the same run")
_WHOLE, _REAL, _LONG = (np.ctypeslib.ndpointer(kind, flags="C") for kind in (np.int32, np.float64, np.int64))


def covers(spec: dict) -> bool:
    return heat_bath.covers(spec) and (spec.get("dynamics") or {}).get("kind", "equilibrium") == "equilibrium"


@functools.lru_cache(maxsize=None)
def _library() -> ctypes.CDLL:
    built = heat_bath.BUILT / f"libgsd_quiet_moves-{hashlib.sha256(SOURCE.read_bytes() + ' '.join(FLAGS).encode()).hexdigest()[:16]}.so"
    if not built.is_file():
        compiler = shutil.which(os.environ.get("CC") or "cc") or shutil.which("gcc")
        if compiler is None:
            raise RuntimeError("the quiet moves need a C compiler, and this machine has none")
        built.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=built.parent) as scratch:
            made = Path(scratch) / built.name
            done = subprocess.run([compiler, *FLAGS, "-o", str(made), str(SOURCE), "-lm"], capture_output=True, text=True)
            if done.returncode != 0:
                raise RuntimeError(f"the quiet moves did not compile: {done.stderr.strip()[:2000]}")
            made.replace(built)
    library, whole, real, at = ctypes.CDLL(str(built)), ctypes.c_int, ctypes.c_double, ctypes.POINTER
    graph = [whole, whole, _WHOLE, _REAL, _REAL, _REAL, real, whole, _REAL, real]
    library.gsd_quiet_moves.argtypes, library.gsd_quiet_moves.restype = [*graph, ctypes.c_long, _WHOLE, _REAL], ctypes.c_long
    library.gsd_quiet_chance.argtypes, library.gsd_quiet_chance.restype = [*graph, real, ctypes.c_char_p], real
    library.gsd_quiet_let_go.argtypes, library.gsd_quiet_let_go.restype = [], None
    library.gsd_quiet_run.argtypes = [*graph, ctypes.c_uint64, whole, real, ctypes.c_int64, whole, real, ctypes.c_char_p, whole, _REAL, _REAL, ctypes.c_void_p, ctypes.c_void_p, _WHOLE, at(whole), at(real), at(real),
                                      at(ctypes.c_int64), at(real), _LONG, at(whole)]
    return library


def _given(spec: dict, n: int, edges) -> list:
    dynamics = spec["dynamics"]
    if not covers(spec):
        raise ValueError("this law has a term or a dynamics the quiet moves do not count")
    held = heat_bath._graph(spec, n, edges, LARGEST)
    held[2] = np.array([tuple(edge) for edge in edges] or [(0, 0)], dtype=np.int32).reshape(-1)
    mix = np.array([float(dynamics["move_mix"].get(kind) or 0.0) for kind in ("add", "delete", "swap")])
    return [*held, float(dynamics.get("beta") or 0.0), int(bool(dynamics.get("zero_temperature"))), mix / mix.sum(), float(dynamics.get("locality") or 0.0)]


def moves(spec: dict, n: int, edges, *, room: int = 1 << 16) -> list[dict]:
    given = _given(spec, n, edges)
    while True:
        who, what = np.zeros(5 * room, dtype=np.int32), np.zeros(2 * room)
        count = _library().gsd_quiet_moves(*given, room, who, what)
        if count <= room:
            break
        room = int(count)
    return [{"off": ((a, b), (c, d)), "on": ((a, c), (b, d)), "change": change, "chance": chance} if kind else {"toggle": (a, b), "change": change, "chance": chance}
            for (kind, a, b, c, d), (change, chance) in zip(who.reshape(-1, 5)[:count].tolist(), what.reshape(-1, 2)[:count].tolist(), strict=True)]


def chance(spec: dict, n: int, edges, *, enough: float = 0.0, stop_file=None) -> float | None:
    found = float(_library().gsd_quiet_chance(*_given(spec, n, edges), float(enough), None if stop_file is None else os.fsencode(str(stop_file))))
    return None if found != found else found


def let_go() -> None:
    _library().gsd_quiet_let_go()


def run(spec: dict, n: int, edges, key: int, *, moves_to: float, last: float = 0.0, most: int = heat_bath.NO_LIMIT, cap: float | None = None, most_edges: int | None = None, seconds: float = heat_bath.FOREVER,
        stop_file=None, marks=(), log: bool = False, check: bool = False) -> dict:
    asked = np.array([float(mark) for mark in marks] or [0.0])
    seen, out, kinds = np.full(2 * len(asked), np.nan), np.zeros(80 * n + 4, dtype=np.int32), np.zeros(len(KINDS) + 1, dtype=np.int64)
    count, why, events = ctypes.c_int(), ctypes.c_int(), ctypes.c_int64()
    at, change, left = (ctypes.c_double(value) for value in (float(last), 0.0, 0.0))
    held = min(n * (n - 1) // 2, 40 * n if cap is None else int(float(cap) * n / 2)) if most_edges is None else min(int(most_edges), 40 * n)
    if log and most > LOGGED:
        raise ValueError(f"a run says its changes one by one up to {LOGGED:,} at a time")
    who, what = (np.zeros(5 * int(most), dtype=np.int32), np.zeros(2 * int(most))) if log else (None, None)
    _library().gsd_quiet_run(*_given(spec, n, edges), int(key), int(check), float(moves_to), int(most), held, float(seconds), None if stop_file is None else os.fsencode(str(stop_file)), len(marks), asked, seen,
                             None if who is None else who.ctypes.data, None if what is None else what.ctypes.data, out, *(ctypes.byref(one) for one in (count, at, change, events, left)), kinds, ctypes.byref(why))
    if why.value < 0:
        raise ArithmeticError("the moves weighed again near a change are not those of the whole graph")
    made = events.value
    return {"contract": CONTRACT, "edges": [tuple(pair) for pair in out[:2 * count.value].reshape(-1, 2).tolist()], "last": at.value, "energy_change": change.value, "events": made,
            "chance_left": left.value, "taken": dict(zip(KINDS, kinds.tolist()[:len(KINDS)], strict=True)), "weighed": int(kinds[len(KINDS)]), "ended": ENDED[why.value],
            **({} if not log else {"log": list(zip(what[:2 * made:2].tolist(), what[1:2 * made:2].tolist(), map(tuple, who[:5 * made].reshape(-1, 5).tolist()), strict=True))}),
            "seen": [{"moves": mark, "edges": int(m), "energy_change": e} for mark, (m, e) in zip(asked.tolist(), seen.reshape(-1, 2).tolist(), strict=True) if len(marks) and m == m]}


__all__ = ["CONTRACT", "ENDED", "KINDS", "LARGEST", "LEFT_OUT", "LOGGED", "SAID", "chance", "covers", "let_go", "moves", "run"]
