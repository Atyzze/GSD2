"""The dial: one energy, four settings. A law here is a handful of numbers; `spec` writes it in GSD's own law language."""
from __future__ import annotations

import math

from . import ROOT  # noqa: F401  (puts gsd/ on the path)
from graph_scale_dynamics.dsl import dsl

RUNGS = (64, 256, 1024, 4096)
BUILT_IN = [
    {"id": "d3", "k": 3, "anchor": 5.0, "square": 6.0, "overlap": 1.0, "beta": 4.0, "swap": 0.15, "name": "Degree 3",
     "aims": "separate cubes", "about": "Three links a node: only a cube reaches the floor."},
    {"id": "d4", "k": 4, "anchor": 5.0, "square": 6.0, "overlap": 1.0, "beta": 4.0, "swap": 0.15, "name": "Degree 4", "control": True,
     "aims": "tori and Klein bottles", "about": "The control, exactly as GSD has it."},
    {"id": "d4n", "k": 4, "anchor": 5.0, "square": 6.0, "overlap": 1.0, "beta": 4.0, "swap": 0.15, "by_size": True, "name": "Degree 4, colder with size",
     "aims": "the same, at every size", "about": "The control's energy at \u03b2 = 0.9 + 0.55 ln N: a larger sheet melts sooner, so it is grown colder."},
    {"id": "d5", "k": 5, "anchor": 5.0, "square": 6.0, "overlap": 1.0, "beta": 4.0, "swap": 0.15, "name": "Degree 5",
     "aims": "negatively curved surfaces", "about": "Five links a node: a sheet closes only with Euler number \u2212N/4."},
    {"id": "d6", "k": 6, "anchor": 10.0, "square": 14.0, "overlap": 1.0, "beta": 4.0, "swap": 0.15, "name": "Degree 6",
     "aims": "flat 3D space", "about": "Six links a node: the 3D grid reaches the floor. No term asks for cubes."},
]


COUPLED = (0.9, 0.55)  # beta(N) = 0.9 + 0.55 ln N: down the middle of the flat valley in which every seed closes soonest (beta 3.0 to 3.6 at N = 64, 3.8 to 4.1 at N = 256), 7 to 16% colder than melting from 64 to 4,096 nodes
MELTS = {64: 2.74, 100: 3.00, 144: 3.34, 256: 3.53, 1024: 4.40, 4096: 4.86}  # the beta at which a sheet of so many nodes melts under the degree-4 law, by lab/melting.py's method


def coupled(n: int) -> float:
    """The beta for n nodes."""
    return round(COUPLED[0] + COUPLED[1] * math.log(n), 2)


def melting(n: int) -> float:
    """The beta at which a sheet of n nodes melts: between the sizes measured on a straight line in ln n, beyond them along the last one."""
    sizes = sorted(MELTS)
    low = max((m for m in sizes[:-1] if m <= n), default=sizes[0])
    high = sizes[sizes.index(low) + 1]
    return MELTS[low] + (MELTS[high] - MELTS[low]) * math.log(n / low) / math.log(high / low)


def at_size(law: dict, n: int) -> dict:
    """The law as a run of this size is given it."""
    return {**law, "beta": coupled(n)} if law.get("by_size") else law


def spec(law: dict) -> dict:
    swap = float(law.get("swap", 0.15))
    each = (1.0 - swap) / 2
    terms = [{"op": "degree_anchor", "params": {"k": int(law["k"])}, "coeff": {"c0": float(law["anchor"]), "scale": "one"}}]
    if float(law["square"]):
        terms.append({"op": "induced_square_count", "params": {}, "coeff": {"c0": -float(law["square"]), "scale": "one"}})
    if float(law["overlap"]):
        terms.append({"op": "square_edge_overlap", "params": {}, "coeff": {"c0": float(law["overlap"]), "scale": "one"}})
    mix = {"add": each, "delete": each, **({"swap": swap} if swap else {})}
    found = {"dsl_version": 1, "init": "empty", "terms": terms, "dynamics": {"kind": "equilibrium", "beta": float(law["beta"]), "move_mix": mix, "sweeps": 250}}
    wrong = dsl.validate(found, complexity_budget=20)
    if wrong:
        raise ValueError("; ".join(wrong))
    return dsl.normalize(found)


def fingerprint(law: dict) -> str:
    return dsl.fingerprint(spec(law))


def formula(law: dict) -> str:
    def n(x):
        return f"{float(x):g}"
    return f"+{n(law['anchor'])}(d\u2212{int(law['k'])})\u00b2 \u2212{n(law['square'])}\u25a1 +{n(law['overlap'])} overlap"


def squares_a_link(law: dict) -> float | None:
    """The number of squares a link likes best: least of -B s/4 + C s(s-1)/2 over whole s."""
    b, c = float(law["square"]), float(law["overlap"])
    if c <= 0:
        return None
    return min(range(0, 33), key=lambda s: (-b * s / 4 + c * s * (s - 1) / 2, s))


def checked(given: dict) -> dict:
    """A law typed on the page, cleaned and refused with words where it is not one."""
    out = {"k": int(given["k"]), "anchor": float(given["anchor"]), "square": float(given["square"]), "overlap": float(given["overlap"]), "beta": float(given["beta"]), "swap": float(given.get("swap", 0.15))}
    if not 1 <= out["k"] <= 32:
        raise ValueError("the target degree lies between 1 and 32")
    if not 0 <= out["swap"] <= 0.9:
        raise ValueError("the share of swaps lies between 0 and 0.9")
    spec(out)
    return out


def floor(law: dict) -> float | None:
    """The lowest energy a node can have under the law, by GSD's own reckoning (research/degree_screen.py)."""
    from graph_scale_dynamics.research import degree_screen
    try:
        with degree_screen.chords_counted():
            return degree_screen.floor_per_node(spec(law), 1024)
    except (ArithmeticError, KeyError, TypeError, ValueError):
        return None
