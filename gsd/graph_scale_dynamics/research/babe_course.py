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

from graph_scale_dynamics.dsl.dsl import coefficient
from graph_scale_dynamics.research import heat_bath
from graph_scale_dynamics.research import quiet_moves as Q

CONTRACT = "gsd-babe-course-1"
SOURCE = Path(__file__).with_suffix(".c")
FLAGS = ("-O3", "-fPIC", "-shared", "-std=gnu11")
TOLD = ("edges", "changes", "square_count", "induced_square_count", "square_edge_overlap", "triangle_count", "beside", "components", "largest_component")
SHAPES, WHOLE = 1, 2
MOST_LINKS = 1024
STEP = np.array([1 if name.startswith("added") else -1 if name.startswith("deleted") else 0 for name in Q.KINDS], dtype=np.int8)
OF_THE_DEGREES = ("degree_square_sum", "wedge_count", "degree_anchor", "degree_anchor_abs", "degree_cube_sum", "degree_fourth_sum")
TERMS = ("edge_count", "square_count", "induced_square_count", "square_edge_overlap", "triangle_count", *OF_THE_DEGREES)
_WHOLE, _REAL, _LONG, _SMALL, _ASKED = (np.ctypeslib.ndpointer(kind, flags="C") for kind in (np.int32, np.float64, np.int64, np.int8, np.uint8))


def covers(spec: dict) -> bool:
    return {term["op"] for term in spec["terms"]} <= set(TERMS)


@functools.lru_cache(maxsize=None)
def _library() -> ctypes.CDLL:
    built = heat_bath.BUILT / f"libgsd_babe_course-{hashlib.sha256(SOURCE.read_bytes() + ' '.join(FLAGS).encode()).hexdigest()[:16]}.so"
    if not built.is_file():
        compiler = shutil.which(os.environ.get("CC") or "cc") or shutil.which("gcc")
        if compiler is None:
            raise RuntimeError("a run's points are counted by a C program, and this machine has no C compiler")
        built.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=built.parent) as scratch:
            made = Path(scratch) / built.name
            done = subprocess.run([compiler, *FLAGS, "-o", str(made), str(SOURCE)], capture_output=True, text=True)
            if done.returncode != 0:
                raise RuntimeError(f"the program that counts a run's points did not compile: {done.stderr.strip()[:2000]}")
            made.replace(built)
    library, whole, long = ctypes.CDLL(str(built)), ctypes.c_int, ctypes.c_int64
    library.gsd_course.argtypes = [whole, long, _WHOLE, long, _REAL, _WHOLE, _SMALL, whole, _REAL, _ASKED, whole, whole, _LONG, _LONG]
    library.gsd_course.restype = whole
    return library


def most_links(n: int) -> int:
    return min(int(n), MOST_LINKS) + 1


@functools.lru_cache(maxsize=None)
def degrees_to(most: int) -> np.ndarray:
    return np.arange(most, dtype=np.int64)


def told(n: int, edges, whens=(), who=(), upto=(0.0,), asked=(SHAPES | WHOLE,), afresh: bool = False) -> tuple[np.ndarray, np.ndarray]:
    links = np.ascontiguousarray(np.asarray(edges, dtype=np.int32).reshape(-1, 2))
    when, moves, marks, what = np.ascontiguousarray(np.asarray(whens, dtype=np.float64)), np.ascontiguousarray(np.asarray(who, dtype=np.int32).reshape(-1, 5)), np.asarray(upto, dtype=np.float64), np.asarray(asked, dtype=np.uint8)
    rows, degrees = np.zeros((len(marks), len(TOLD)), dtype=np.int64), np.zeros((len(marks), most_links(n)), dtype=np.int64)
    if len(when) != len(moves) or len(what) != len(marks):
        raise ValueError("a change has one time and one move, and a point one question")
    if not _library().gsd_course(int(n), len(links), links, len(when), when, moves, STEP, len(marks), marks, what, most_links(n), int(afresh), rows, degrees):
        raise ArithmeticError("a change takes off a link that is not there, or the squares of a point do not add up")
    if degrees[:, -1].any():
        raise ValueError(f"a node of this graph has {MOST_LINKS:,} links or more, which is more than are counted here")
    return rows, degrees


def most_of(degrees: np.ndarray) -> int:
    return int(np.flatnonzero(degrees)[-1])


def observed(op: str, k: int, row: dict, degrees: np.ndarray) -> float:
    if op == "edge_count":
        return float(row["edges"])
    if op in heat_bath.OF_A_DEGREE:
        return float(int((heat_bath.OF_A_DEGREE[op](degrees_to(len(degrees)), k) * degrees).sum()))
    return float(row[op])


def terms_of(spec: dict, n: int, row: dict, degrees: np.ndarray) -> list[dict]:
    out = []
    for index, term in enumerate(spec["terms"]):
        params, by = dict(term.get("params") or {}), float(coefficient(term, n))
        found = observed(term["op"], int(params.get("k", 0)), row, degrees)
        out.append({"term_index": index, "op": term["op"], "params": params, "scale": (term.get("coeff") or {}).get("scale", "one"), "coefficient": by, "observable": found, "energy_component": by * found})
    return out


def exchanges_made(row: dict, degrees: np.ndarray) -> float:
    m = int(row["edges"])
    if m < 2:
        return 0.0
    return max(0.0, (m * (m - 1) - int((degrees_to(len(degrees)) * (degrees_to(len(degrees)) - 1) * degrees).sum()) - (int(row["beside"]) - 3 * int(row["triangle_count"])) + 2 * int(row["square_count"])) / (m * (m - 1)))


__all__ = ["CONTRACT", "MOST_LINKS", "SHAPES", "STEP", "TERMS", "TOLD", "WHOLE", "covers", "degrees_to", "exchanges_made", "most_links", "most_of", "observed", "terms_of", "told"]
