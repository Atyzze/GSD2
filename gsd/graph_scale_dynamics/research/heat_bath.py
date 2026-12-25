from __future__ import annotations

import ctypes
import functools
import hashlib
import os
import platform
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from graph_scale_dynamics.dsl.dsl import coefficient

CONTRACT = "gsd-heat-bath-1"
SOURCE = Path(__file__).with_suffix(".c")
BUILT = Path(__file__).resolve().parents[2] / "var" / "engines"
LARGEST = 1024
OF_THE_GRAPH = ("edge_count", "triangle_count", "triangle_edge_overlap", "square_count", "square_edge_overlap", "induced_square_count",
                "degree_neighbor_gradient")
OF_A_DEGREE = {"degree_square_sum": lambda d, k: d * d, "wedge_count": lambda d, k: d * (d - 1) // 2, "degree_anchor": lambda d, k: (d - k) ** 2,
               "degree_anchor_abs": lambda d, k: abs(d - k), "degree_cube_sum": lambda d, k: d ** 3, "degree_fourth_sum": lambda d, k: d ** 4}
TERMS = (*OF_THE_GRAPH, *OF_A_DEGREE)
KEPT = ("time", "edges", "degree_square_sum", "triangles", "squares", "energy")
NO_LIMIT, FOREVER = 2 ** 62, 1e300
ENDED = ("span", "events", "mean_degree_cap", "seconds", "at_rest")
_WHOLE = np.ctypeslib.ndpointer(np.int32, flags="C")
_REAL = np.ctypeslib.ndpointer(np.float64, flags="C")


def covers(spec: dict) -> bool:
    return {term["op"] for term in spec["terms"]} <= set(TERMS)


def _flags() -> list[str]:
    return ["-O3", "-fPIC", "-shared", "-std=gnu11", *(["-mpopcnt"] if platform.machine() in ("x86_64", "AMD64") else [])]


def library_path() -> Path:
    built = BUILT / f"libgsd_heat_bath-{hashlib.sha256(SOURCE.read_bytes() + ' '.join(_flags()).encode()).hexdigest()[:16]}.so"
    if built.is_file():
        return built
    compiler = shutil.which(os.environ.get("CC") or "cc") or shutil.which("gcc")
    if compiler is None:
        raise RuntimeError("the heat bath needs a C compiler, and this machine has none")
    built.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=built.parent) as scratch:
        made = Path(scratch) / built.name
        done = subprocess.run([compiler, *_flags(), "-o", str(made), str(SOURCE), "-lm"], capture_output=True, text=True)
        if done.returncode != 0:
            raise RuntimeError(f"the heat bath did not compile: {done.stderr.strip()[:2000]}")
        made.replace(built)
    return built


@functools.lru_cache(maxsize=None)
def _library() -> ctypes.CDLL:
    library, whole, real = ctypes.CDLL(str(library_path())), ctypes.c_int, ctypes.c_double
    graph = [whole, whole, _WHOLE, _REAL, _REAL, _REAL]
    library.gsd_heat_bath_changes.argtypes = [*graph, _REAL]
    library.gsd_heat_bath_run.argtypes = [*graph, real, whole, ctypes.c_uint64, real, real, whole, ctypes.c_int64, whole, real, _REAL, _WHOLE,
                                          ctypes.POINTER(whole), ctypes.POINTER(ctypes.c_int64), ctypes.POINTER(ctypes.c_int64), ctypes.POINTER(real), ctypes.POINTER(whole)]
    return library


def _graph(spec: dict, n: int, edges, largest: int = LARGEST) -> list:
    if not 2 <= int(n) <= largest:
        raise ValueError(f"it runs 2 to {largest:,} nodes, not {int(n):,}: it holds something for every pair of them")
    beyond = sorted({term["op"] for term in spec["terms"]} - set(TERMS))
    if beyond:
        raise ValueError(f"the heat bath does not count {', '.join(beyond)}")
    pairs = {(min(int(u), int(v)), max(int(u), int(v))) for u, v in edges}
    if len(pairs) != len(edges) or any(u == v or u < 0 or v >= n for u, v in pairs):
        raise ValueError("the edges name a pair twice, a loop or a node that is not there")
    coupling, degree_change, degree_size = np.zeros(len(OF_THE_GRAPH)), np.zeros(n), np.zeros(n)
    for term in spec["terms"]:
        value, op = coefficient(term, n), term["op"]
        if op in OF_THE_GRAPH:
            coupling[OF_THE_GRAPH.index(op)] += value
            continue
        k = int((term.get("params") or {}).get("k", 0))
        steps = value * np.array([OF_A_DEGREE[op](d + 1, k) - OF_A_DEGREE[op](d, k) for d in range(n)], dtype=float)
        degree_change += steps
        degree_size += np.abs(steps)
    listed = np.array(sorted(pairs) or [(0, 0)], dtype=np.int32).reshape(-1)
    return [int(n), len(pairs), listed, coupling, degree_change, degree_size]


def changes(spec: dict, n: int, edges) -> np.ndarray:
    out = np.empty(n * (n - 1) // 2)
    if _library().gsd_heat_bath_changes(*_graph(spec, n, edges), out) != 0:
        raise MemoryError("the heat bath found no room for the graph")
    return out


def run(spec: dict, n: int, edges, seed: int, *, span: float, burn: float = 0.0, batches: int = 20, most: int = NO_LIMIT,
        cap: float | None = None, seconds: float = FOREVER) -> dict:
    dynamics = spec["dynamics"]
    out, ended = np.empty((int(batches), len(KEPT))), np.empty(n * (n - 1), dtype=np.int32)
    count, events, last_fall, left, why = ctypes.c_int(), ctypes.c_int64(), ctypes.c_int64(), ctypes.c_double(), ctypes.c_int()
    most_edges = n * (n - 1) // 2 if cap is None else int(float(cap) * n / 2)
    failed = _library().gsd_heat_bath_run(*_graph(spec, n, edges), float(dynamics["beta"]), int(bool(dynamics.get("zero_temperature"))), int(seed),
                                          float(burn), float(span), int(batches), int(most), most_edges, float(seconds), out, ended, ctypes.byref(count),
                                          ctypes.byref(events), ctypes.byref(last_fall), ctypes.byref(left), ctypes.byref(why))
    if failed:
        raise MemoryError("the heat bath found no room for a rate of every pair")
    covered = out[out[:, 0] > 0]
    return {"contract": CONTRACT, "edges": [tuple(pair) for pair in ended[:2 * count.value].reshape(-1, 2).tolist()], "events": events.value,
            "last_fall": last_fall.value, "ended": ENDED[why.value], "rate_left": left.value, "time": covered[:, 0], "means": covered[:, 1:] / covered[:, :1]}


__all__ = ["CONTRACT", "ENDED", "FOREVER", "KEPT", "LARGEST", "TERMS", "changes", "covers", "library_path", "run"]
