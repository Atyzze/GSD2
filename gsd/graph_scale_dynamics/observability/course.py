from __future__ import annotations

import time

import numpy as np

from graph_scale_dynamics.domain import chain_list as CL

CONTRACT = "gsd-course-2"
CONTRACTS = ("gsd-course-1", CONTRACT)
CENSUS_UP_TO = 65_536
DIAMETER_UP_TO = 16_384
IN_THE_BUNDLE_FROM = 4_096
READ = ("edges", "max_degree", "components", "giant", "cycle_rank", "diameter_lower", "diameter_upper",
        "assortativity", "giant_leaves", "giant_max_degree")
START_READ = ("kept", "lost_nodes", "lost_most", "new_nodes", "new_most")
KINDS = ("add", "delete", "swap")
SETTLED_COUNTS = ("edges", "kept", "cycle_rank")
SETTLED_SHARE = 0.005
SETTLED_GIANT = 0.02
LOOKED_AT = (*SETTLED_COUNTS, "giant")


def _round(value, digits: int = 6):
    return None if value is None else float(f"{float(value):.{digits}g}")


def _pairs(edges) -> np.ndarray:
    return np.asarray(edges if isinstance(edges, np.ndarray) else list(edges), dtype=np.int64).reshape(-1, 2)


def keys_of(edges, n: int) -> np.ndarray:
    pairs = _pairs(edges)
    if not len(pairs):
        return np.zeros(0, dtype=np.int64)
    return np.unique(pairs.min(axis=1) * int(n) + pairs.max(axis=1))


def starts_of(one_shot: dict | None, n: int, seed: int) -> dict:
    n = int(n)
    if n > CENSUS_UP_TO or n == 0 or not isinstance(one_shot, dict):
        return {}
    from graph_scale_dynamics.measurements.calibration import control_family_edges
    from graph_scale_dynamics.scaleflow.one_shot import edges_of_a_family
    out = {CL.FROM_EMPTY: np.zeros(0, dtype=np.int64)} if one_shot.get("only") in (None, CL.FROM_EMPTY) else {}
    given = one_shot.get("given_start") if isinstance(one_shot.get("given_start"), dict) else None
    if given is not None:
        edges = given.get("edges")
        if edges is None and given.get("family"):
            edges = control_family_edges(str(given["family"]), n, seed=int(seed))
        if edges is not None:
            out[CL.GIVEN] = keys_of(edges, n)
    for start in one_shot.get("more_given") or []:
        edges = edges_of_a_family(str(start["family"]), n, int(seed), control_family_edges)
        if edges is not None:
            out[str(start["name"])] = keys_of(edges, n)
    return out


def _where(keys: np.ndarray, n: int) -> tuple[int, int]:
    if not keys.size:
        return 0, 0
    touched = np.bincount(np.concatenate([keys // n, keys % n]), minlength=n)
    return int(np.count_nonzero(touched)), int(touched.max())


def start_counts(n: int, edges, first: np.ndarray) -> dict:
    n = int(n)
    now = keys_of(edges, n)
    kept = np.intersect1d(now, first, assume_unique=True)
    lost_nodes, lost_most = _where(np.setdiff1d(first, kept, assume_unique=True), n)
    new_nodes, new_most = _where(np.setdiff1d(now, kept, assume_unique=True), n)
    return {"kept": int(kept.size), "lost_nodes": lost_nodes, "lost_most": lost_most, "new_nodes": new_nodes,
            "new_most": new_most}


def metrics_of(n: int, edges, first: np.ndarray | None = None, *, degrees_of_the_giant: bool = False) -> dict:
    n = int(n)
    if n > CENSUS_UP_TO or n == 0:
        return {"edges": int(len(edges))}
    pairs = _pairs(edges)
    degrees = np.bincount(pairs.reshape(-1), minlength=n) if len(pairs) else np.zeros(n, dtype=np.int64)
    out = {"edges": int(len(pairs)), "max_degree": int(degrees.max())}
    from scipy.sparse import csgraph

    from graph_scale_dynamics.measurements import structure_census as SC
    adj = SC._adjacency(n, pairs)
    degree = np.asarray(adj.sum(axis=1), dtype=np.int64).ravel()
    count, labels = csgraph.connected_components(adj, directed=False)
    members = np.flatnonzero(labels == int(np.argmax(np.bincount(labels, minlength=count))))
    sub = adj[members][:, members].tocsr()
    sub_edges = int(sub.nnz) // 2
    own = degree[members]
    out.update(components=int(count), giant=_round(len(members) / n),
               cycle_rank=int(max(0, sub_edges - len(members) + 1)), assortativity=_round(SC._assortativity(adj, degree)),
               giant_leaves=int(np.count_nonzero(own == 1)), giant_max_degree=int(own.max()) if len(own) else 0)
    if n <= DIAMETER_UP_TO:
        diameter = SC._eccentricity_sweep(sub)
        out.update(diameter_lower=diameter.get("lower_bound"), diameter_upper=diameter.get("upper_bound"))
    if degrees_of_the_giant:
        out["giant_degrees"] = [int(v) for v in np.bincount(own)] if len(own) else []
    if first is not None:
        out.update(start_counts(n, pairs, first))
    return out


def accepted_of(block: dict) -> int:
    counted = block.get("accepted") if isinstance(block.get("accepted"), dict) else {}
    return sum(int(counted.get(kind) or 0) for kind in KINDS)


def _as_before(held, first: np.ndarray | None, accepted: int) -> dict | None:
    if not isinstance(held, dict) or "giant_degrees" not in held or held.get("accepted") != accepted:
        return None
    if ("kept" in held) != (first is not None):
        return None
    return dict(held)


def point(checkpoint: dict | None, n: int, *, units=None, starts: dict | None = None, before: dict | None = None) -> dict | None:
    if not isinstance(checkpoint, dict):
        return None
    began = time.monotonic()
    chains = {}
    for block in checkpoint.get("chains") or []:
        name = str(block.get("start"))
        first = (starts or {}).get(name)
        accepted = accepted_of(block)
        again = _as_before(((before or {}).get("chains") or {}).get(name), first, accepted)
        chains[name] = again if again is not None else dict(metrics_of(
            n, block.get("edge_list") or [], first, degrees_of_the_giant=True), accepted=accepted)
    if not chains:
        return None
    return {"sweeps": checkpoint.get("cumulative_sweeps"), "moves": checkpoint.get("cumulative_moves"),
            "units": units, "chains": chains, "seconds": round(time.monotonic() - began, 4)}


def at_the_chunk(state: dict, n: int, *, starts: dict | None = None, before: dict | None = None) -> dict | None:
    if state.get("in_chunk"):
        return None
    history = state.get("history") or []
    return point(state.get("checkpoint"), n, units=(history[-1] or {}).get("work_units") if history else None,
                 starts=starts, before=before)


def at_the_end(envelope: dict, *, starts: dict | None = None, before: dict | None = None) -> dict | None:
    if envelope.get("n") is None:
        return None
    history = envelope.get("sampling_checkpoints") or []
    units = (history[-1] or {}).get("work_units") if history and isinstance(history[-1], dict) else None
    return point(envelope.get("sampling_checkpoint"), int(envelope["n"]), units=units, starts=starts, before=before)


def _without_the_degrees(found: dict) -> dict:
    return dict(found, chains={name: {key: value for key, value in read.items() if key != "giant_degrees"}
                               for name, read in (found.get("chains") or {}).items()})


def late_of(envelope: dict, starts: dict | None) -> dict:
    if not starts or envelope.get("n") is None:
        return {}
    n = int(envelope["n"])
    out = {}
    for block in CL.blocks(envelope):
        name, late = str(block.get("start")), block.get("late_change")
        first = starts.get(name)
        if first is None or not isinstance(late, dict) or late.get("from_move") is None:
            continue
        added, removed = keys_of(late.get("added") or [], n), keys_of(late.get("removed") or [], n)
        out[name] = {"from_move": int(late["from_move"]), "added": int(added.size), "removed": int(removed.size),
                     "start_lost": int(np.intersect1d(removed, first, assume_unique=True).size),
                     "start_back": int(np.intersect1d(added, first, assume_unique=True).size)}
    return out


def course_of(points: list[dict], end: dict | None, *, starts: dict | None = None, late: dict | None = None) -> dict:
    kept = [p for p in points if isinstance(p, dict)]
    if end is not None and kept and kept[-1].get("sweeps") == end.get("sweeps"):
        kept[-1] = dict(end, seconds=round(float(kept[-1].get("seconds") or 0) + float(end.get("seconds") or 0), 4))
    elif end is not None:
        kept.append(end)
    kept = [_without_the_degrees(p) for p in kept[:-1]] + kept[-1:]
    out = {"contract": CONTRACT, "points": kept, "seconds": round(sum(float(p.get("seconds") or 0) for p in kept), 4)}
    if starts:
        out["starts"] = {str(name): int(first.size) for name, first in starts.items()}
    if late:
        out["late"] = late
    return out


def agree(one: dict, other: dict, n: int) -> bool:
    return (all(abs(float(one.get(key) or 0) - float(other.get(key) or 0)) <= SETTLED_SHARE * int(n) for key in SETTLED_COUNTS)
            and abs(float(one.get("giant") or 0.0) - float(other.get("giant") or 0.0)) <= SETTLED_GIANT)


def settled(looks: list[dict], n: int) -> int | None:
    read = [look for look in looks if look.get("sweeps") and look.get("edges") is not None]
    first = None
    for look in reversed(read):
        if not agree(look, read[-1], n):
            break
        first = int(look["sweeps"])
    return first


def looks_of_chain(compact: dict, chain: str | None) -> list[dict]:
    course = compact.get("course") if isinstance(compact.get("course"), dict) else {}
    return [{"sweeps": p.get("sweeps"), **{key: held.get(key) for key in LOOKED_AT}} for p in course.get("points") or []
            for held in [(p.get("chains") or {}).get(str(chain)) or {}] if held.get("edges") is not None]


def of_chain(compact: dict, chain: str | None) -> list | None:
    course = compact.get("course") if isinstance(compact.get("course"), dict) else None
    if course is None or chain is None or int(compact.get("n") or 0) < IN_THE_BUNDLE_FROM:
        return None
    out = [dict({"sweeps": p.get("sweeps"), "units": p.get("units")}, **(p.get("chains") or {}).get(str(chain), {}))
           for p in course.get("points") or [] if str(chain) in (p.get("chains") or {})]
    return out or None


def start_of_chain(compact: dict, chain: str | None) -> dict | None:
    course = compact.get("course") if isinstance(compact.get("course"), dict) else None
    starts = (course or {}).get("starts")
    if not isinstance(starts, dict) or chain is None or str(chain) not in starts:
        return None
    read = [(p.get("sweeps"), (p.get("chains") or {}).get(str(chain)) or {}) for p in course.get("points") or []]
    read = [(sweeps, found) for sweeps, found in read if isinstance(found.get("kept"), int)]
    if not read:
        return None
    least_at, least = min(read, key=lambda held: held[1]["kept"])
    end = read[-1][1]
    late = (course.get("late") or {}).get(str(chain)) or {}
    return {"edges": int(starts[str(chain)]), "end_edges": end.get("edges"), "points": len(read),
            "least": int(least["kept"]), "least_sweeps": least_at,
            **{key: end.get(key) for key in START_READ},
            "late_lost": late.get("start_lost"), "late_back": late.get("start_back"), "late_from_move": late.get("from_move"),
            "late_added": late.get("added"), "late_removed": late.get("removed")}


def largest_piece_of_chain(compact: dict, chain: str | None) -> dict | None:
    course = compact.get("course") if isinstance(compact.get("course"), dict) else None
    points = (course or {}).get("points") or []
    end = ((points[-1].get("chains") or {}).get(str(chain)) if points and chain is not None else None) or {}
    if "giant_leaves" not in end:
        return None
    return {"share": end.get("giant"), "cycle_rank": end.get("cycle_rank"), "leaves": end.get("giant_leaves"),
            "max_degree": end.get("giant_max_degree"), "degrees": end.get("giant_degrees")}


__all__ = ["CENSUS_UP_TO", "CONTRACT", "CONTRACTS", "DIAMETER_UP_TO", "IN_THE_BUNDLE_FROM", "KINDS", "READ",
           "START_READ", "accepted_of", "agree", "at_the_chunk", "at_the_end", "course_of", "keys_of",
           "largest_piece_of_chain", "late_of", "looks_of_chain", "metrics_of", "of_chain", "point", "settled",
           "start_counts", "start_of_chain", "starts_of"]
