from __future__ import annotations

import math

from graph_scale_dynamics.domain import chain_list as CL

CONTRACT = "gsd-settled-1"
KEY = "settles_by"
STILL_CHANGING = "STILL_CHANGING"
DOUBLINGS = 5
FEWEST_POINTS = 12
STEADY, SURE = 1.5, 3.0
QUIET_SWEEPS, QUIET_SHARE, LOWEST_SHARE = 1000, 0.5, 0.2
SAME = 1e-9
STANDS = ("lowest", "quiet")
JUNCTION, FEWEST_LOOKS, FEWEST_JUNCTIONS = 3, 4, 3
OBSERVED = {"energy": "energy", "edges": "edges", "degree_variance": "spread of the degrees", "isolated_fraction": "share of nodes with no edge",
            "components": "number of pieces", "largest_component": "largest piece"}
SAID = ("a chain has settled when nothing it is watched for moves any more: over the last five doublings of its sweeps, and over the last one alone, its energy, its edges, the spread of its "
        "degrees, its nodes with no edge, its pieces, its largest piece and its junctions show no trend of three of their own errors, and the share of its moves taken stays within half as much again. "
        "It has ended too where no move was taken for as long as it had run before and a thousand sweeps at the least, and where it has stood on the lowest energy any graph can have under "
        "its law for a fifth of its run and none of the above but the share has a trend in that time. Neither time nor work is asked")


def asked(one_shot: dict | None) -> bool:
    found = (one_shot or {}).get(KEY)
    if found not in (None, CONTRACT):
        raise ValueError(f"a chain settles by {CONTRACT} in this build, not by {found!r}")
    return found is not None


def of_limits(spec: dict | None) -> dict:
    found = ((spec or {}).get("limits") or {}).get(KEY)
    return {} if found is None else {KEY: found}


def problems(limits: dict) -> list[str]:
    return [] if limits.get(KEY) in (None, CONTRACT) else [f"limits.{KEY} is {CONTRACT} in this build"]


def _moves(row: dict, side: str) -> int:
    return sum(int(row.get(f"{side}_{kind}") or 0) for kind in ("add", "delete", "swap"))


def quiet_moves(rows: list[dict]) -> int:
    last = _moves(rows[-1], "accepted")
    return int(rows[-1]["move"]) - int(next(row for row in rows if _moves(row, "accepted") == last)["move"])


def moves_at_the_lowest(rows: list[dict], floor: float | None) -> int:
    held = None
    for row in reversed(rows):
        if floor is None or float(row["energy"]) > floor + SAME * max(1.0, abs(floor)):
            break
        held = row
    return 0 if held is None else int(rows[-1]["move"]) - int(held["move"])


def shares_taken(rows: list[dict], doublings: int = DOUBLINGS) -> list[tuple[int, int]]:
    last = int(rows[-1]["move"])
    ends = [next((row for row in reversed(rows) if 2 ** back * int(row["move"]) <= last), rows[0]) for back in range(doublings + 1)]
    return [(_moves(now, "accepted") - _moves(then, "accepted"), _moves(now, "proposed") - _moves(then, "proposed")) for now, then in zip(ends, ends[1:], strict=False)]


def share_moves(rows: list[dict]) -> str | None:
    found = [(taken / tried, taken, tried) for taken, tried in shares_taken(rows) if tried > 0]
    if len(found) < DOUBLINGS:
        return "not five doublings long yet"
    most, least = max(found), min(found)
    if not least[1]:
        return "no move was taken for a doubling, and not yet for as long as it had run before"
    apart = (most[0] - least[0]) / math.sqrt(max(1, most[1]) / most[2] ** 2 + max(1, least[1]) / least[2] ** 2)
    return None if most[0] <= STEADY * least[0] or apart <= SURE else f"the share of its moves taken went between {least[0]:.3g} and {most[0]:.3g} over five doublings"


def line_of(rows: list[dict], key: str) -> dict | None:
    from graph_scale_dynamics.measurements.certificate import BY_TAU, widened_line
    late = [row for row in rows if int(row["move"]) > 0 and isinstance(row.get(key), (int, float))]
    line = widened_line([math.log2(int(row["move"])) for row in late], [float(row[key]) for row in late], widening=BY_TAU) if len(late) >= FEWEST_POINTS else None
    return line if line is not None and line["z"] > SURE else None


def trend_of(rows: list[dict], key: str) -> str | None:
    last = int(rows[-1]["move"])
    for span, words in ((2, "last doubling"), (2 ** DOUBLINGS, "last five doublings")):
        line = line_of([row for row in rows if span * int(row["move"]) >= last], key)
        if line is not None:
            return f"its {OBSERVED[key]} went by {line['drift']:+.3g} over the {words}, {line['z']:.3g} of its own errors"
    return None


def drifts_since(rows: list[dict], move: int) -> list[str]:
    since = [row for row in rows if int(row["move"]) >= move]
    return [key for key in OBSERVED if line_of(since, key) is not None]


def junctions(edges, n: int) -> int:
    import numpy as np
    pairs = np.asarray(edges, dtype=np.int64).reshape(-1, 2)
    return int((np.bincount(pairs.ravel(), minlength=int(n)) >= JUNCTION).sum()) if len(pairs) else 0


def junctions_move(looks: list[tuple[int, int]]) -> str | None:
    from graph_scale_dynamics.measurements.certificate import widened_line
    late = [(sweeps, count) for sweeps, count in looks if 2 ** DOUBLINGS * sweeps >= looks[-1][0]]
    if len(late) < FEWEST_LOOKS:
        return None
    line = widened_line([math.log2(sweeps) for sweeps, _count in late], [float(count) for _sweeps, count in late])
    moves = line is not None and line["z"] > SURE and abs(line["drift"]) >= FEWEST_JUNCTIONS
    return f"its junctions went from {late[0][1]:,} to {late[-1][1]:,} over the last five doublings" if moves else None


def reading(rows: list[dict], n: int, floor: float | None = None, looks: list[tuple[int, int]] | None = None) -> dict:
    ran, lowest = int(rows[-1]["move"]), moves_at_the_lowest(rows, floor)
    if quiet_moves(rows) >= max(QUIET_SWEEPS * int(n), QUIET_SHARE * ran):
        return {"settled": True, "how": "quiet"}
    if lowest >= max(QUIET_SWEEPS * int(n), LOWEST_SHARE * ran) and not drifts_since(rows, ran - lowest):
        return {"settled": True, "how": "lowest"}
    moving = [found for found in (share_moves(rows), *(trend_of(rows, key) for key in OBSERVED), junctions_move(looks) if looks else None) if found]
    return {"settled": not moving, "how": None if moving else "level", **({"moving": moving} if moving else {})}


def ended(found: dict) -> bool:
    return bool(found) and all(row.get("how") in STANDS for row in found.values())


def looks_before(history: list[dict], name: str) -> list[tuple[int, int]]:
    held = [(int(row["cumulative_sweeps"]), ((row.get("certificate") or {}).get("settled") or {}).get(name) or {}) for row in history]
    return [(sweeps, int(row["junctions"])) for sweeps, row in held if row.get("junctions") is not None]


def failures(envelope: dict, spec: dict, history: list[dict] = ()) -> tuple[dict, list[dict]]:
    from graph_scale_dynamics.scaleflow import equilibration as eq
    n, now, found = int(envelope["n"]), int(envelope.get("cumulative_sweeps") or 0), {}
    for name in eq.deciding_chains(envelope)["decide"]:
        rows = CL.trajectory(envelope, name)
        if rows:
            count = junctions(CL.edges(envelope, name), n)
            found[name] = dict(reading(rows, n, lowest_of(spec, n), [*looks_before(history, name), (now, count)]), junctions=count)
    return found, [{"code": STILL_CHANGING, "detail": f"{eq.chain_words(name)}: {'; '.join(row['moving'])}", "chains": [str(name)]} for name, row in found.items() if not row["settled"]]


def lowest_of(spec: dict, n: int) -> float | None:
    from graph_scale_dynamics.research import degree_screen
    try:
        found = degree_screen.floor_per_node(spec, int(n))
    except (ArithmeticError, KeyError, TypeError, ValueError):
        return None
    return None if found is None else float(found) * int(n)


__all__ = ["CONTRACT", "DOUBLINGS", "KEY", "OBSERVED", "SAID", "STILL_CHANGING", "STANDS", "asked", "drifts_since", "ended", "failures", "junctions", "junctions_move", "line_of", "looks_before", "lowest_of", "moves_at_the_lowest", "of_limits", "problems", "quiet_moves", "reading", "share_moves", "shares_taken",
           "trend_of"]
