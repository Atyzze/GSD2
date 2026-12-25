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
from graph_scale_dynamics.research import sheet_moves as S

CONTRACT = "gsd-babe-moves-1"
SOURCE = Path(__file__).with_suffix(".c")
CORE = SOURCE.with_name("babe_core.c")
LARGEST = 32768
NEEDS, FLAGS = S.NEEDS, S.FLAGS
LEFT_OUT, LOGGED, KINDS, ENDED = Q.LEFT_OUT, Q.LOGGED, Q.KINDS, Q.ENDED
FOR_ROOM, BY_THE_QUIET_ENGINE = 6, 32
WEIGHTS = {"induced_square_count": -6.0, "square_edge_overlap": 1.0}
SAID = ("the quiet engine's runs to the last bit, for the law a283415b (babe) and laws that differ from it in what a node's degree costs only: every pair of links far from each other is priced by the two links alone and counted, "
        "not listed, and after a change only what stands near it is weighed again")
_USED: list[ctypes.CDLL] = []
_WHOLE, _REAL, _LONG = (np.ctypeslib.ndpointer(kind, flags="C") for kind in (np.int32, np.float64, np.int64))


def covers(spec: dict, n: int) -> bool:
    if not 2 <= int(n) <= LARGEST or S.lacking() or not Q.covers(spec):
        return False
    dynamics = spec["dynamics"]
    held = {term["op"]: float(term["coeff"]["c0"]) for term in spec["terms"] if term["op"] in WEIGHTS}
    others = [term for term in spec["terms"] if term["op"] not in WEIGHTS]
    return (held == WEIGHTS and all(term["coeff"].get("scale", "one") == "one" and float(term["coeff"]["c0"]).is_integer() and (term["op"].startswith("degree_") and term["op"] != "degree_neighbor_gradient" or term["op"] == "edge_count") for term in others)
            and not float(dynamics.get("locality") or 0.0) and (bool(dynamics.get("zero_temperature")) or float(dynamics.get("beta") or 0.0) >= 3.75))


@functools.lru_cache(maxsize=None)
def _library() -> ctypes.CDLL:
    if S.lacking():
        raise RuntimeError(f"the babe engine needs a processor with {', '.join(S.lacking())}, which this one has not")
    told = b"".join(path.read_bytes() for path in (SOURCE, CORE, Q.SOURCE)) + " ".join(FLAGS).encode()
    built = heat_bath.BUILT / f"libgsd_babe_moves-{hashlib.sha256(told).hexdigest()[:16]}.so"
    if not built.is_file():
        compiler = shutil.which(os.environ.get("CC") or "cc") or shutil.which("gcc")
        if compiler is None:
            raise RuntimeError("the babe engine needs a C compiler, and this machine has none")
        built.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=built.parent) as scratch:
            made = Path(scratch) / built.name
            done = subprocess.run([compiler, *FLAGS, "-o", str(made), str(SOURCE), "-lm"], capture_output=True, text=True)
            if done.returncode != 0:
                raise RuntimeError(f"the babe engine did not compile: {done.stderr.strip()[:2000]}")
            made.replace(built)
    library, whole, real, at = ctypes.CDLL(str(built)), ctypes.c_int, ctypes.c_double, ctypes.POINTER
    graph = [whole, whole, _WHOLE, _REAL, _REAL, _REAL, real, whole, _REAL]
    library.gsd_babe_chance.argtypes, library.gsd_babe_chance.restype = graph, real
    library.gsd_babe_let_go.argtypes, library.gsd_babe_let_go.restype = [], None
    library.gsd_babe_run.argtypes = [*graph, ctypes.c_uint64, whole, real, ctypes.c_int64, whole, real, ctypes.c_char_p, whole, _REAL, _REAL, ctypes.c_void_p, ctypes.c_void_p, _WHOLE, at(whole), at(real), at(real),
                                     at(ctypes.c_int64), at(real), _LONG, at(whole)]
    _USED.append(library)
    return library


def _given(spec: dict, n: int, edges) -> list:
    if not covers(spec, n):
        raise ValueError(f"the babe engine does not make this law's runs at {int(n):,} nodes")
    held = heat_bath._graph(spec, n, edges, LARGEST)
    dynamics = spec["dynamics"]
    held[2] = np.array([tuple(edge) for edge in edges] or [(0, 0)], dtype=np.int32).reshape(-1)
    mix = np.array([float(dynamics["move_mix"].get(kind) or 0.0) for kind in ("add", "delete", "swap")])
    return [*held, float(dynamics.get("beta") or 0.0), int(bool(dynamics.get("zero_temperature"))), mix / mix.sum()]


def chance(spec: dict, n: int, edges, *, enough: float = 0.0, stop_file=None) -> float | None:
    found = float(_library().gsd_babe_chance(*_given(spec, n, edges)))
    return Q.chance(spec, n, edges, enough=enough, stop_file=stop_file) if found != found else found


def let_go() -> None:
    for library in _USED:
        library.gsd_babe_let_go()


def _part(spec, n, edges, key, *, moves_to, last, most, held, seconds, stop_file, marks, log, check) -> dict:
    asked = np.array([float(mark) for mark in marks] or [0.0])
    seen, out, kinds = np.full(2 * len(asked), np.nan), np.zeros(80 * n + 4, dtype=np.int32), np.zeros(len(KINDS) + 1, dtype=np.int64)
    count, why, events = ctypes.c_int(), ctypes.c_int(), ctypes.c_int64()
    at, change, left = (ctypes.c_double(value) for value in (float(last), 0.0, 0.0))
    who, what = (np.zeros(5 * int(most) + 5, dtype=np.int32), np.zeros(2 * int(most) + 2)) if log else (None, None)
    _library().gsd_babe_run(*_given(spec, n, edges), int(key), int(check), float(moves_to), int(most), held, float(seconds), None if stop_file is None else os.fsencode(str(stop_file)), len(marks), asked, seen,
                            None if who is None else who.ctypes.data, None if what is None else what.ctypes.data, out, *(ctypes.byref(one) for one in (count, at, change, events, left)), kinds, ctypes.byref(why))
    if why.value == -2:
        raise ArithmeticError("the moves counted after a change are not those counted afresh")
    made = events.value
    return {"edges": [tuple(pair) for pair in out[:2 * count.value].reshape(-1, 2).tolist()], "last": at.value, "energy_change": change.value, "events": made, "chance_left": left.value, "taken": kinds.tolist()[:len(KINDS)],
            "weighed": int(kinds[len(KINDS)]), "ended": None if why.value == FOR_ROOM else ENDED[why.value],
            "log": [] if not log else list(zip(what[:2 * made:2].tolist(), what[1:2 * made:2].tolist(), map(tuple, who[:5 * made].reshape(-1, 5).tolist()), strict=True)),
            "seen": [{"moves": mark, "edges": int(m), "energy_change": e} for mark, (m, e) in zip(asked.tolist(), seen.reshape(-1, 2).tolist(), strict=True) if len(marks) and m == m]}


def run(spec: dict, n: int, edges, key: int, *, moves_to: float, last: float = 0.0, most: int = heat_bath.NO_LIMIT, cap: float | None = None, most_edges: int | None = None, seconds: float = heat_bath.FOREVER,
        stop_file=None, marks=(), log: bool = False, check: bool = False) -> dict:
    if log and most > LOGGED:
        raise ValueError(f"a run says its changes one by one up to {LOGGED:,} at a time")
    held = min(n * (n - 1) // 2, 40 * n if cap is None else int(float(cap) * n / 2)) if most_edges is None else min(int(most_edges), 40 * n)
    whole = {"contract": CONTRACT, "edges": edges, "last": float(last), "energy_change": 0.0, "events": 0, "chance_left": 0.0, "taken": [0] * len(KINDS), "weighed": 0, "ended": None, "log": [], "seen": [], "handed_back": 0}
    ours = True
    while whole["ended"] is None:
        left = [mark for mark in marks if mark not in {row["moves"] for row in whole["seen"]}]
        rest = int(most) - whole["events"]
        if ours:
            part = _part(spec, n, whole["edges"], key, moves_to=moves_to, last=whole["last"], most=rest, held=held, seconds=seconds, stop_file=stop_file, marks=left, log=log, check=check)
        else:
            few = min(rest, BY_THE_QUIET_ENGINE)
            part = Q.run(spec, n, whole["edges"], key, moves_to=moves_to, last=whole["last"], most=few, most_edges=held, seconds=seconds, stop_file=stop_file, marks=left, log=log)
            part = {**part, "log": part.get("log", []), "taken": list(part["taken"].values()), "ended": None if part["ended"] == "events" and few < rest else part["ended"]}
            whole["handed_back"] += part["events"]
        whole["seen"] += [{**row, "energy_change": row["energy_change"] + whole["energy_change"]} for row in part["seen"]]
        for key_ in ("energy_change", "events", "weighed"):
            whole[key_] += part[key_]
        whole["taken"] = [one + more for one, more in zip(whole["taken"], part["taken"], strict=True)]
        whole["log"] += part["log"]
        whole.update({key_: part[key_] for key_ in ("edges", "last", "chance_left", "ended")})
        ours = not ours
    whole["taken"] = dict(zip(KINDS, whole["taken"], strict=True))
    if not log:
        whole.pop("log")
    return whole


__all__ = ["CONTRACT", "ENDED", "KINDS", "LARGEST", "LEFT_OUT", "LOGGED", "NEEDS", "SAID", "chance", "covers", "let_go", "run"]
