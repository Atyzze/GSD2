from __future__ import annotations

import contextlib
import contextvars
import math

CONTRACT = "gsd-paper-screen-1"
CHORDS_CONTRACT = "gsd-floor-with-chords-1"
_CHORDS = contextvars.ContextVar("chords_counted", default=False)
MOST_DEGREE = 64
DEFAULT_CAP = 16.0
DEFAULT_N = 4096
SHAPE_COMPETES = 0.1
TIE = 1e-9

PER_NODE = {
    "degree_anchor": lambda d, k: float((d - k) ** 2),
    "degree_anchor_abs": lambda d, k: float(abs(d - k)),
    "degree_square_sum": lambda d, k: float(d * d),
    "degree_cube_sum": lambda d, k: float(d ** 3),
    "degree_fourth_sum": lambda d, k: float(d ** 4),
    "edge_count": lambda d, k: d / 2.0,
    "wedge_count": lambda d, k: d * (d - 1) / 2.0,
}
SHAPE_TERMS = ("triangle_count", "triangle_edge_overlap", "square_count", "square_edge_overlap",
               "induced_square_count", "ollivier_curvature")
NEVER_BELOW_ZERO = SHAPE_TERMS[:-1] + ("degree_neighbor_gradient",)
HELD_BY_OVERLAP = ((("triangle_count",), "triangle_edge_overlap", 3), (("square_count", "induced_square_count"), "square_edge_overlap", 4))

EMPTY, PAIRS, RINGS, OPEN, DENSE = "empty", "pairs", "rings", "open", "dense"
FORCED, SET_BY_DEGREE, SHAPED, LOOSE, TIED, NO_DEGREE = (
    "forced", "set by degree", "shaped", "loose", "tie", "no degree terms")
RANKS = {SHAPED: 0, NO_DEGREE: 0, LOOSE: 0, SET_BY_DEGREE: 1, TIED: 2, FORCED: 3}
ON_PAPER = (FORCED,)
FORCED_WORDS = {EMPTY: "the graph stays empty", PAIRS: "isolated pairs", RINGS: "a set of rings, d = 1 whatever else",
                DENSE: "its chains end at the degree cap"}


def _coefficient(term: dict, n: int) -> float:
    from graph_scale_dynamics.dsl.dsl import coefficient
    return float(coefficient(term, int(n)))


def term_label(index: int, term: dict) -> str:
    k = (term.get("params") or {}).get("k")
    return f"term {index + 1} {term['op']}" + ("" if k is None else f" k={k}")


def per_node(spec: dict, n: int, degree: int, *, scaled: dict[int, float] | None = None) -> float:
    total = 0.0
    for index, term in enumerate((spec or {}).get("terms") or []):
        energy = PER_NODE.get(term.get("op"))
        if energy is None:
            continue
        factor = 1.0 if scaled is None else float(scaled.get(index, 1.0))
        total += factor * _coefficient(term, n) * energy(int(degree), int((term.get("params") or {}).get("k") or 0))
    return total


def node_terms(spec: dict) -> list[int]:
    return [i for i, t in enumerate((spec or {}).get("terms") or []) if t.get("op") in PER_NODE]


def floor_per_edge(spec: dict, n: int) -> float | None:
    held: dict[str, float] = {}
    for term in (spec or {}).get("terms") or []:
        if term.get("op") not in PER_NODE:
            held[str(term.get("op"))] = held.get(str(term.get("op")), 0.0) + _coefficient(term, n)
    floor = 0.0
    for shapes, overlap, edges in HELD_BY_OVERLAP:
        gain, cost = sum(min(0.0, held.pop(shape, 0.0)) for shape in shapes) / edges, held.pop(overlap, 0.0)
        if cost < 0 or (gain < 0 and cost <= 0):
            return None
        if gain < 0:
            most = math.floor(0.5 - gain / cost)
            floor += min(gain * share + cost * share * (share - 1) / 2.0 for share in (most, most + 1))
    return None if any(op not in NEVER_BELOW_ZERO or value < 0 for op, value in held.items()) else floor


def _least_of(gain: float, cost: float) -> float | None:
    if cost < 0 or (gain < 0 and cost <= 0):
        return None
    most = max(0, math.floor(0.5 - gain / cost)) if gain < 0 else 0
    return min(gain * share + cost * share * (share - 1) / 2.0 for share in (most, most + 1)) if gain < 0 else 0.0


def floor_with_chords(spec: dict, n: int) -> float | None:
    held: dict[str, float] = {}
    for term in (spec or {}).get("terms") or []:
        if term.get("op") not in PER_NODE:
            held[str(term.get("op"))] = held.get(str(term.get("op")), 0.0) + _coefficient(term, n)
    every = held.pop("square_count", 0.0)
    without_a_chord = every + held.pop("induced_square_count", 0.0)
    triangles = _least_of(held.pop("triangle_count", 0.0) / 3.0, held.pop("triangle_edge_overlap", 0.0) + min(0.0, every))
    squares = _least_of(without_a_chord / 4.0, held.pop("square_edge_overlap", 0.0))
    if triangles is None or squares is None or any(op not in NEVER_BELOW_ZERO or value < 0 for op, value in held.items()):
        return None
    return triangles + squares


@contextlib.contextmanager
def chords_counted(on: bool = True):
    before = _CHORDS.set(bool(on))
    try:
        yield
    finally:
        _CHORDS.reset(before)


def floor_per_node(spec: dict, n: int) -> float | None:
    an_edge = floor_per_edge(spec, n)
    if _CHORDS.get():
        an_edge = max((found for found in (an_edge, floor_with_chords(spec, n)) if found is not None), default=None)
    if not node_terms(spec) or an_edge is None:
        return None
    return min(per_node(spec, n, degree) + an_edge * degree / 2.0 for degree in range(int(n)))


def _class_of(degree: int, cap: float) -> str:
    if degree == 0:
        return EMPTY
    if degree == 1:
        return PAIRS
    if degree == 2:
        return RINGS
    if degree > cap:
        return DENSE
    return OPEN


def _held(spec: dict, index: int, n: int, best: int) -> dict:
    term = spec["terms"][index]
    k = int((term.get("params") or {}).get("k") or 0)
    coefficient, energy = _coefficient(term, n), PER_NODE[term["op"]]
    base = {d: per_node(spec, n, d) for d in range(MOST_DEGREE + 1)}
    own = {d: coefficient * energy(d, k) for d in range(MOST_DEGREE + 1)}
    lo, hi, below, above = 0.0, math.inf, None, None
    for d in range(MOST_DEGREE + 1):
        if d == best:
            continue
        a = (base[d] - own[d]) - (base[best] - own[best])
        b = own[d] - own[best]
        if b > 0:
            bound = -a / b
            if bound > lo:
                lo, below = bound, d
        elif b < 0:
            bound = -a / b
            if bound < hi:
                hi, above = bound, d
    return {"term": term_label(index, term), "down": round(min(1.0, max(0.0, 1.0 - lo)), 6),
            "up": None if math.isinf(hi) else round(max(0.0, hi - 1.0), 6),
            "below": below, "above": above}


def screen(spec: dict, *, n: int = DEFAULT_N, cap: float = DEFAULT_CAP) -> dict:
    dynamics = (spec or {}).get("dynamics") or {}
    zero = bool(dynamics.get("zero_temperature"))
    beta = None if zero else float(dynamics.get("beta") or 0.0)
    shape = sum(abs(_coefficient(t, n)) for t in (spec or {}).get("terms") or [] if t.get("op") in SHAPE_TERMS)
    out = {"contract": CONTRACT, "n": int(n), "cap": float(cap), "zero_temperature": zero,
           "shape": round(shape, 6), "degree": None, "next": None, "gap": None, "class": None,
           "pinned": None, "shape_against_degree": None, "verdict": NO_DEGREE, "edges": []}
    if not node_terms(spec):
        out["words"] = "no term of it sets a node's degree on its own: the paper says nothing"
        out["rank"] = RANKS[NO_DEGREE]
        return out
    energies = {d: per_node(spec, n, d) for d in range(MOST_DEGREE + 1)}
    order = sorted(energies, key=lambda d: (energies[d], d))
    best, second = order[0], order[1]
    gap = energies[second] - energies[best]
    scale = max(1.0, abs(energies[best]))
    kind = _class_of(best, cap)
    pinned = True if zero else beta * gap >= 1.0
    against = None if gap <= TIE * scale else shape / gap
    out.update(degree=best, next=second, gap=round(gap, 6), per_node=round(energies[best], 6),
               next_per_node=round(energies[second], 6), **{"class": kind}, pinned=bool(pinned),
               beta_gap=None if zero else round(beta * gap, 6),
               shape_against_degree=None if against is None else round(against, 6))
    if gap <= TIE * scale:
        verdict = TIED
        words = (f"degrees {min(best, second)} and {max(best, second)} tie at {energies[best]:.4g} a node: "
                 "the law sits on a degree boundary")
    elif not pinned:
        verdict = LOOSE
        words = (f"degree {best} is best by {gap:.3g} a node, against a heat of 1/beta = {1.0 / beta:.3g}: "
                 "the degree terms do not pin it")
    elif against >= SHAPE_COMPETES:
        verdict = SHAPED
        words = (f"its degree terms want degree {best} (by {gap:.3g} a node), and its triangle and square terms "
                 f"weigh {against:.2g} of that: they can move the degree and choose a structure")
    elif kind != OPEN:
        verdict = FORCED
        words = (f"every node wants degree {best} ({energies[best]:.4g} a node against {energies[second]:.4g} "
                 f"for degree {second}): {FORCED_WORDS[kind]}")
    else:
        verdict = SET_BY_DEGREE
        words = (f"every node wants degree {best} (by {gap:.3g} a node); its triangle and square terms weigh "
                 f"{against:.2g} of that: the degree decides, the start the rest")
    out.update(verdict=verdict, words=words, rank=RANKS[verdict])
    if verdict in (FORCED, SET_BY_DEGREE):
        out["edges"] = [_held(spec, index, n, best) for index in node_terms(spec)]
    return out


def edges_words(found: dict) -> list[str]:
    out = []
    for edge in found.get("edges") or []:
        down = ("at any weaker strength" if edge["down"] >= 1.0 else
                f"down to {1.0 - edge['down']:.3g} times (then degree {edge['below']})")
        up = ("at any stronger strength" if edge["up"] is None else
              f"up to {1.0 + edge['up']:.3g} times (then degree {edge['above']})")
        out.append(f"{edge['term']}: degree {found['degree']} holds {down} and {up}")
    return out


__all__ = ["CHORDS_CONTRACT", "CONTRACT", "DENSE", "EMPTY", "FORCED", "LOOSE", "NO_DEGREE", "ON_PAPER", "OPEN", "PAIRS", "PER_NODE",
           "RANKS", "RINGS", "SET_BY_DEGREE", "SHAPED", "SHAPE_COMPETES", "SHAPE_TERMS", "TIED", "chords_counted", "edges_words",
           "floor_per_edge", "floor_per_node", "floor_with_chords", "node_terms", "per_node", "screen", "term_label"]
