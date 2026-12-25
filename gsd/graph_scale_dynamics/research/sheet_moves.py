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
from graph_scale_dynamics.research import quiet_moves as Q

CONTRACT = "gsd-sheet-moves-1"
SOURCE = Path(__file__).with_suffix(".c")
SIZES = (64, 128, 256)
LARGEST = SIZES[-1]
NEEDS = ("avx512f", "avx512bw", "avx512dq", "avx512vl", "bmi1", "popcnt")
QUICKER = ("avx512_vbmi2",)
PLAIN = "GSD_SHEET_PLAIN"
FLAGS = (*Q.FLAGS, "-mavx512f", "-mavx512bw", "-mavx512dq", "-mavx512vl", "-mbmi", "-mpopcnt")
LEFT_OUT, LOGGED, KINDS, ENDED = Q.LEFT_OUT, Q.LOGGED, Q.KINDS, Q.ENDED
SAID = ("the quiet engine's runs to the last bit, for graphs small enough that a node's links to all the others are one register: the price of every exchange of two links is a sum of rows looked up, thirty-two at a time, "
        "and the whole graph is weighed afresh after each change")
_USED: list[ctypes.CDLL] = []
_WHOLE, _REAL, _LONG = (np.ctypeslib.ndpointer(kind, flags="C") for kind in (np.int32, np.float64, np.int64))


@functools.lru_cache(maxsize=None)
def lacking(cpuinfo: str = "/proc/cpuinfo", needs: tuple[str, ...] = NEEDS) -> tuple[str, ...]:
    try:
        said = next((line for line in Path(cpuinfo).read_text(encoding="utf-8", errors="replace").splitlines() if line.startswith("flags")), "")
    except OSError:
        said = ""
    return tuple(name for name in needs if name not in said.split())


def covers(spec: dict, n: int) -> bool:
    return 2 <= int(n) <= LARGEST and not lacking() and Q.covers(spec) and all(term["op"] != "degree_neighbor_gradient" for term in spec["terms"])


@functools.lru_cache(maxsize=None)
def _library(nodes: int, quicker: bool) -> ctypes.CDLL:
    if lacking():
        raise RuntimeError(f"the sheet engine needs a processor with {', '.join(lacking())}, which this one has not")
    flags = (*FLAGS, *(["-mavx512vbmi2"] if quicker else []), f"-DNODES={nodes}")
    built = heat_bath.BUILT / f"libgsd_sheet_moves-{hashlib.sha256(SOURCE.read_bytes() + Q.SOURCE.read_bytes() + ' '.join(flags).encode()).hexdigest()[:16]}.so"
    if not built.is_file():
        compiler = shutil.which(os.environ.get("CC") or "cc") or shutil.which("gcc")
        if compiler is None:
            raise RuntimeError("the sheet engine needs a C compiler, and this machine has none")
        built.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=built.parent) as scratch:
            made = Path(scratch) / built.name
            done = subprocess.run([compiler, *flags, "-o", str(made), str(SOURCE), "-lm"], capture_output=True, text=True)
            if done.returncode != 0:
                raise RuntimeError(f"the sheet engine did not compile: {done.stderr.strip()[:2000]}")
            made.replace(built)
    library, whole, real, at = ctypes.CDLL(str(built)), ctypes.c_int, ctypes.c_double, ctypes.POINTER
    graph = [whole, whole, _WHOLE, _REAL, _REAL, _REAL, real, whole, _REAL, real]
    library.gsd_sheet_moves.argtypes, library.gsd_sheet_moves.restype = [*graph, ctypes.c_long, _WHOLE, _REAL], ctypes.c_long
    library.gsd_sheet_chance.argtypes, library.gsd_sheet_chance.restype = [*graph, real, ctypes.c_char_p], real
    library.gsd_sheet_let_go.argtypes, library.gsd_sheet_let_go.restype = [], None
    library.gsd_sheet_told.argtypes, library.gsd_sheet_told.restype = [at(ctypes.c_int64), at(ctypes.c_int64)], None
    library.gsd_sheet_run.argtypes = [*graph, ctypes.c_uint64, whole, real, ctypes.c_int64, whole, real, ctypes.c_char_p, whole, _REAL, _REAL, ctypes.c_void_p, ctypes.c_void_p, _WHOLE, at(whole), at(real), at(real),
                                      at(ctypes.c_int64), at(real), _LONG, at(whole)]
    _USED.append(library)
    return library


def _held_by(n: int) -> ctypes.CDLL:
    return _library(next(size for size in SIZES if n <= size), not lacking(needs=QUICKER) and not os.environ.get(PLAIN))


def _given(spec: dict, n: int, edges) -> list:
    if not covers(spec, n):
        raise ValueError(f"the sheet engine does not make this law's runs at {int(n):,} nodes")
    return Q._given(spec, n, edges)


def moves(spec: dict, n: int, edges, *, room: int = 1 << 16) -> list[dict]:
    given = _given(spec, n, edges)
    while True:
        who, what = np.zeros(5 * room, dtype=np.int32), np.zeros(2 * room)
        count = _held_by(n).gsd_sheet_moves(*given, room, who, what)
        if count <= room:
            break
        room = int(count)
    return [{"off": ((a, b), (c, d)), "on": ((a, c), (b, d)), "change": change, "chance": chance} if kind else {"toggle": (a, b), "change": change, "chance": chance}
            for (kind, a, b, c, d), (change, chance) in zip(who.reshape(-1, 5)[:count].tolist(), what.reshape(-1, 2)[:count].tolist(), strict=True)]


def chance(spec: dict, n: int, edges, *, enough: float = 0.0, stop_file=None) -> float | None:
    found = float(_held_by(n).gsd_sheet_chance(*_given(spec, n, edges), float(enough), None if stop_file is None else os.fsencode(str(stop_file))))
    return None if found != found else found


def told(n: int) -> dict:
    weighed, handed = ctypes.c_int64(), ctypes.c_int64()
    _held_by(n).gsd_sheet_told(ctypes.byref(weighed), ctypes.byref(handed))
    return {"weighed": weighed.value, "handed_back": handed.value}


def let_go() -> None:
    for library in _USED:
        library.gsd_sheet_let_go()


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
    _held_by(n).gsd_sheet_run(*_given(spec, n, edges), int(key), int(check), float(moves_to), int(most), held, float(seconds), None if stop_file is None else os.fsencode(str(stop_file)), len(marks), asked, seen,
                              None if who is None else who.ctypes.data, None if what is None else what.ctypes.data, out, *(ctypes.byref(one) for one in (count, at, change, events, left)), kinds, ctypes.byref(why))
    if why.value < 0:
        raise ArithmeticError("the moves held after a change are not the quiet engine's")
    made = events.value
    return {"contract": CONTRACT, "edges": [tuple(pair) for pair in out[:2 * count.value].reshape(-1, 2).tolist()], "last": at.value, "energy_change": change.value, "events": made,
            "chance_left": left.value, "taken": dict(zip(KINDS, kinds.tolist()[:len(KINDS)], strict=True)), "weighed": int(kinds[len(KINDS)]), "ended": ENDED[why.value],
            **({} if not log else {"log": list(zip(what[:2 * made:2].tolist(), what[1:2 * made:2].tolist(), map(tuple, who[:5 * made].reshape(-1, 5).tolist()), strict=True))}),
            "seen": [{"moves": mark, "edges": int(m), "energy_change": e} for mark, (m, e) in zip(asked.tolist(), seen.reshape(-1, 2).tolist(), strict=True) if len(marks) and m == m]}


__all__ = ["CONTRACT", "ENDED", "KINDS", "LARGEST", "LEFT_OUT", "LOGGED", "NEEDS", "PLAIN", "QUICKER", "SAID", "SIZES", "chance", "covers", "lacking", "let_go", "moves", "run", "told"]
