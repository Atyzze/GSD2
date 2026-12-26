"""The laws of the lab. One of the dial is a handful of numbers; one written on the Custom tab is a whole law in GSD's own language, any of its terms, moves
and temperatures. `spec` writes either in that language, `whole` with the way its temperature follows the size of the graph, and `at_size` as a run is given it."""
from __future__ import annotations

import math

from . import ROOT  # noqa: F401  (puts gsd/ on the path)
from graph_scale_dynamics.domain.model import candidate_id
from graph_scale_dynamics.domain.randomness import derive_seed
from graph_scale_dynamics.dsl import dsl

RUNGS = (64, 256, 1024, 4096)
BUILT_IN = [  # a folder has only FIRST, degree 4 (_degree_4), until others are added; these three stand under "Start from" on the Custom tab
    {"id": "d3", "k": 3, "anchor": 5.0, "square": 6.0, "overlap": 1.0, "beta": 4.0, "swap": 0.15, "name": "Degree 3",
     "aims": "separate cubes", "about": "Three links a node: only a cube reaches the floor."},
    {"id": "d5", "k": 5, "anchor": 5.0, "square": 6.0, "overlap": 1.0, "beta": 4.0, "swap": 0.15, "name": "Degree 5",
     "aims": "negatively curved surfaces", "about": "Five links a node: a sheet closes only with Euler number \u2212N/4."},
    {"id": "d6", "k": 6, "anchor": 10.0, "square": 14.0, "overlap": 1.0, "beta": 4.0, "swap": 0.15, "name": "Degree 6",
     "aims": "flat 3D space", "about": "Six links a node: the 3D grid reaches the floor. No term asks for cubes."},
]


CONTROL = {"id": "d4", "k": 4, "anchor": 5.0, "square": 6.0, "overlap": 1.0, "beta": 4.0, "swap": 0.15, "name": "Degree 4 at beta 4", "aims": "tori and Klein bottles", "about": "GSD's a283415b, at one temperature for every size."}
RETIRED = (CONTROL["id"],)  # no law of the page since build 10: at beta 4 a sheet of 1,024 nodes melts. Its energy is that of the degree 4 law, and what it was run on stays in the data
COUPLED = (0.9, 0.55)  # beta(N) = 0.9 + 0.55 ln N: down the middle of the flat valley in which every seed closes soonest (beta 3.0 to 3.6 at N = 64, 3.8 to 4.1 at N = 256), 7 to 16% colder than melting from 64 to 4,096 nodes
MELTS = {64: 2.74, 100: 3.00, 144: 3.34, 256: 3.53, 1024: 4.40, 4096: 4.86}  # the beta at which a sheet of so many nodes melts under the degree-4 law, by lab/melting.py's method


def coupled(n: int) -> float:
    """The beta for n nodes, to two decimals."""
    return round(COUPLED[0] + COUPLED[1] * math.log(n), 2)


def melting(n: int) -> float:
    """The beta at which a sheet of n nodes melts: between the sizes measured on a straight line in ln n, beyond them along the last one."""
    sizes = sorted(MELTS)
    low = max((m for m in sizes[:-1] if m <= n), default=sizes[0])
    high = sizes[sizes.index(low) + 1]
    return MELTS[low] + (MELTS[high] - MELTS[low]) * math.log(n / low) / math.log(high / low)


def at_size(law: dict, n: int) -> dict:
    """The law as a run of this size is given it. One of the Custom tab keeps its own name (`runs_as`), so that a seed of it here is the same run as in GSD."""
    if "spec" not in law:
        return law
    dynamics = law["spec"]["dynamics"]
    beta = beta_at(dynamics, n)
    if not beta > 0:
        raise ValueError(f"{law.get('name') or 'this law'} has no temperature at N = {n:,}: beta would be {beta:g}")
    return {**law, "beta": beta, "runs_as": whole_name(law), "spec": {**law["spec"], "dynamics": {**{key: value for key, value in dynamics.items() if key != "beta_scale"}, "beta": beta, "sweeps": SWEEPS}}}


def as_begun(law: dict, n: int, state: dict | None) -> tuple[dict, dict | None]:
    """A run that goes on keeps the beta and the name it began with, also where the lab reckons them otherwise by now. (law, what to keep with its state)"""
    if "runs_as" not in law:
        return law, None
    began = (state or {}).get("began_as") or ({"beta": coupled(n), "runs_as": None} if state and law.get("by_size") else None)  # GSDv2b5 kept none: its beta had two decimals
    if began:
        law = {**law, **began, "spec": {**law["spec"], "dynamics": {**law["spec"]["dynamics"], "beta": began["beta"]}}}
    return law, {"beta": law["beta"], "runs_as": law["runs_as"]}


# ---- a temperature that follows the size of the graph, as GSD's law language has it from pull request 220 on (dsl.beta_scale; gsd/ here is older)

BETA_AT = 256  # the size at which a law's beta is the number written in it
PLUS = "plus_log_N"
BETA_SCALES = ("one", "log_N", "inv_log_N", "inv_N", "inv_sqrt_N", "power", PLUS)
BETA_NUMBERS = {"power": ("p", 2.0), PLUS: ("r", 100.0)}  # the number that goes with it, and how large it may be
BETA_SIZES = (64, 1048576)  # it stays above 0 from the one to the other
SWEEPS = 250  # GSD's own, which the lab doubles from


def follows(dynamics: dict) -> dict | None:
    """How beta goes with N, or None where it does not."""
    given = dynamics.get("beta_scale")
    if not given or dynamics.get("zero_temperature"):
        return None
    name = str(given["scale"])
    number = BETA_NUMBERS.get(name, (None, 0))[0]
    value = None if number is None else dsl._norm_float(given[number])
    return None if name == "one" or value == 0 else {"scale": name, **({} if number is None else {number: value})}


def beta_at(dynamics: dict, n: int) -> float:
    beta, given = float(dynamics["beta"]), follows(dynamics)
    if given is None:
        return beta
    if given["scale"] == PLUS:
        return dsl._norm_float(beta + given["r"] * math.log(max(1, int(n)) / BETA_AT))
    scale = {"coeff": {**given, "c0": 1.0}}
    return dsl._norm_float(beta * dsl.coefficient(scale, int(n)) / dsl.coefficient(scale, BETA_AT))


def _scale_problems(dynamics: dict) -> list[str]:
    given = dynamics.get("beta_scale")
    if given is None:
        return []
    name = given.get("scale") if isinstance(given, dict) else None
    if name not in BETA_SCALES:
        return [f"beta can follow N by one of {', '.join(BETA_SCALES)}"]
    number, most = BETA_NUMBERS.get(name, (None, 0))
    if set(given) != {"scale", *([number] if number else [])}:
        return [f"{name} needs the number {number} and nothing else" if number else f"{name} takes no number"]
    if number and (isinstance(given[number], bool) or not isinstance(given[number], (int, float)) or not abs(given[number]) <= most):
        return [f"{number} lies between {-most:g} and {most:g}"]
    ends = {n: beta_at(dynamics, n) for n in BETA_SIZES}
    return [f"beta would be {beta:g} at N = {n:,}, and it has to stay above 0 from {BETA_SIZES[0]:,} to {BETA_SIZES[1]:,} nodes" for n, beta in ends.items() if not beta > 0]


def normal(given: dict) -> dict:
    """A law in GSD's language, cleaned, with the way its beta follows N; refused with words where it is none."""
    if not isinstance(given, dict) or not isinstance(given.get("terms"), list) or not isinstance(given.get("dynamics"), dict):
        raise ValueError("a law is an object with its terms and its dynamics")
    dynamics = dict(given["dynamics"])
    dynamics.setdefault("kind", "equilibrium")
    dynamics.setdefault("sweeps", SWEEPS)
    plain = {"dsl_version": 1, "init": "empty", "terms": given["terms"], "dynamics": {key: value for key, value in dynamics.items() if key != "beta_scale"}}
    wrong = dsl.validate(plain, complexity_budget=1000)
    if not wrong:
        wrong = _scale_problems(dynamics)
    if wrong:
        raise ValueError("; ".join(wrong))
    out, way = dsl.normalize(plain), follows(dynamics)
    return {**out, "dynamics": {**out["dynamics"], **({"beta_scale": way} if way else {})}}


def whole(law: dict) -> dict:
    """The law with the way its temperature follows N, as its card shows it and a file holds it."""
    return law["spec"] if "spec" in law else spec(law)


def whole_name(law: dict) -> str:
    """GSD's own hash of it."""
    return candidate_id(whole(law))


SHEETS = {"induced_square_count": -1.0, "square_edge_overlap": 1.0}


def as_the_dial(found: dict) -> dict | None:
    """The numbers k, anchor, square and overlap of a law that has these terms and no others, the same at every N."""
    held = {term["op"]: term for term in found["terms"]}
    if len(held) != len(found["terms"]) or "degree_anchor" not in held or set(held) - {"degree_anchor", *SHEETS} or any(term["coeff"]["scale"] != "one" for term in found["terms"]):
        return None
    return {"k": held["degree_anchor"]["params"]["k"], "anchor": held["degree_anchor"]["coeff"]["c0"], **{name: sign * held[op]["coeff"]["c0"] if op in held else 0.0 for name, (op, sign) in zip(("square", "overlap"), SHEETS.items(), strict=True)}}


def custom(given: dict) -> dict:
    """A law of the Custom tab: the whole of it, and what the rest of the lab asks of every law: the number of links a node is to have (None where no term says) and beta."""
    found = normal(given)
    wanted = [(term["coeff"]["c0"] * dsl.coefficient({"coeff": {**term["coeff"], "c0": 1.0}}, BETA_AT), term["params"]["k"]) for term in found["terms"] if term["op"] in ("degree_anchor", "degree_anchor_abs") and term["coeff"]["c0"] > 0]
    return {"spec": found, "beta": found["dynamics"]["beta"], "swap": found["dynamics"]["move_mix"].get("swap", 0.0), **(as_the_dial(found) or {"k": max(wanted)[1] if wanted else None})}


def makes_sheets(law: dict) -> bool:
    """Has it the degree 4 law's energy, so that the melting points measured (MELTS) say where its sheets melt?"""
    return not is_frozen(law) and as_the_dial(whole(law)) == {key: CONTROL[key] for key in ("k", "anchor", "square", "overlap")}


def is_frozen(law: dict) -> bool:
    """Is it frozen, with no temperature at all?"""
    return "spec" in law and bool(law["spec"]["dynamics"].get("zero_temperature"))


def spec(law: dict) -> dict:
    if "spec" in law:
        return dsl.normalize({**law["spec"], "dynamics": {key: value for key, value in law["spec"]["dynamics"].items() if key != "beta_scale"}})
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
    return whole_name(law) if "spec" in law else dsl.fingerprint(spec(law))


NAMES = {"edge_count": "links", "degree_square_sum": "d\u00b2", "degree_cube_sum": "d\u00b3", "degree_fourth_sum": "d\u2074", "degree_neighbor_gradient": "uneven neighbours", "wedge_count": "corners", "triangle_count": "\u25b3",
         "triangle_edge_overlap": "\u25b3 overlap", "square_count": "\u25a1 any", "induced_square_count": "\u25a1", "square_edge_overlap": "overlap", "ollivier_curvature": "curvature"}
TIMES = {"one": "", "log_N": " lnN", "inv_log_N": "/lnN", "inv_N": "/N", "inv_sqrt_N": "/\u221aN"}


def _term(term: dict) -> str:
    c0, scale, k = term["coeff"]["c0"], term["coeff"]["scale"], term["params"].get("k")
    name = f"(d\u2212{k})\u00b2" if term["op"] == "degree_anchor" else f"|d\u2212{k}|" if term["op"] == "degree_anchor_abs" else NAMES.get(term["op"], term["op"].replace("_", " "))
    gap = "" if name[0] in "(|\u25a1\u25b3" else " "
    return f"{'\u2212' if c0 < 0 else '+'}{abs(c0):g}{TIMES.get(scale, f' N^{term['coeff'].get('p', 0):g}')}{gap}{name}"


def formula(law: dict) -> str:
    def n(x):
        return f"{float(x):g}"
    if "anchor" not in law:
        return " ".join(_term(term) for term in law["spec"]["terms"])
    return f"+{n(law['anchor'])}(d\u2212{int(law['k'])})\u00b2 \u2212{n(law['square'])}\u25a1 +{n(law['overlap'])} overlap"


def squares_a_link(law: dict) -> float | None:
    """The number of squares a link likes best: least of -B s/4 + C s(s-1)/2 over whole s."""
    b, c = float(law.get("square") or 0), float(law.get("overlap") or 0)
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


def floor(law: dict, n: int | None = None) -> float | None:
    """The lowest energy a node can have under the law, by GSD's own reckoning (research/degree_screen.py). None where it is not known; without a size, also where it is not the same at every one."""
    from graph_scale_dynamics.research import degree_screen
    if n is None and any(term["coeff"]["scale"] != "one" for term in spec(law)["terms"]):
        return None
    try:
        with degree_screen.chords_counted():
            return degree_screen.floor_per_node(spec(law), n or 1024)
    except (ArithmeticError, KeyError, TypeError, ValueError):
        return None


DEGREE_BEFORE = 3.637129  # links a node of every random start until build 15, which was GSD's one for its study
def in_four(mark: str) -> str:
    """GSD's hash of a law as its card writes it, 4~8~4."""
    return f"{mark[:4]}~{mark[28:36]}~{mark[-4:]}"


MOST_AT_THE_START = 30  # links a node: a run ends where a graph passes 32


def start_degree(law: dict, n: int, seed: int) -> float:
    """The mean degree of the random graph a seed begins with: drawn for each seed by itself, evenly between none and twice the links the law wants, so that half of them have too few links and half too many. The same seed always draws the same."""
    most = min(2.0 * (law.get("k") or 4), MOST_AT_THE_START, n - 1)
    share = derive_seed("gsdv2-random-start-mean-degree", int(n), int(seed)) / float(2 ** 256)
    return max(0.01, round(most * (1.0 - share), 2))


def _degree_4() -> dict:
    """CONTROL's energy at the coupled beta: 3.95 at 256 nodes, and 0.55 more for each e-fold of them, which is 0.9 + 0.55 ln N."""
    found = spec(CONTROL)
    found["dynamics"].update(beta=coupled(BETA_AT), beta_scale={"scale": PLUS, "r": COUPLED[1]})
    return {**custom(found), "id": "d4n", "by_size": True, "control": True, "at_first": True, "name": "Degree 4", "aims": "tori and Klein bottles", "about": "Grown colder the larger it is, at \u03b2 = 0.9 + 0.55 ln N, since a larger sheet melts sooner."}


BUILT_IN.insert(1, _degree_4())
FIRST = BUILT_IN[1]  # the first row of the grid, always there
EXAMPLES = [law for law in BUILT_IN if law is not FIRST]
