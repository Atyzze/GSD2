"""At which temperature does a sheet of n nodes melt? By free energies, not by waiting for it.

Two states compete under the degree-4 law. The sheet: 4 below zero a node, and about n!/8n ways to name the nodes of each folding. The liquid: four links a
node, squares here and there, no order over a distance, and far more ways. GSD's paper (section 6) sets the sheet against a graph drawn wholly at random, for
which the count is known exactly. The liquid that runs really pass through already holds many squares, so it lies much lower. Its free energy is that of the
random graph plus what the squares bring, and that is the area under its mean energy from infinite heat (beta 0) down to where one stands:
        ln Z(beta) = ln (number of random graphs with four links a node) - integral of <energy> from 0 to beta
Where the two are level, the sheet melts. Warmer than that no run can end on a sheet, however long it is.

Up to beta 2 every node is held at four links by a stiff degree term (which then costs nothing); beyond, the law is taken as it is.
"""
from __future__ import annotations

import math
import os
import time

import numpy as np

from . import laws
from .trial import D, E

LAW = next(law for law in laws.BUILT_IN if law.get("control"))
WARM = [round(0.1 * step, 2) for step in range(1, 10)]
STEP, COLDEST = 0.25, 7.0
STIFF = 100.0  # beta times the degree term, up to beta 2
WAYS_TO_FOLD = {64: (99, 0.36), 256: (483, 0.38)}  # of a torus, and the share of Klein bottles besides (the paper's table 3.3)


def sweeps_at(beta: float, n: int) -> float:
    """Long enough for the liquid to settle at that temperature, going on from the last one. The drift within what is averaged is kept with each point."""
    return 3e3 if beta <= 1 else 1e4 if beta <= 1.5 else 1e5 if beta <= 2.25 else 1e6 if beta <= 3 else 1e7 if beta <= 3.75 else 3e7 if n <= 1024 else 5e7


def shuffled(n: int, rng) -> np.ndarray:
    """A random graph with four links at every node: links of a ring crossed 200 n times."""
    links = [(i, (i + step) % n) for i in range(n) for step in (1, 7)]
    have = {(min(a, b), max(a, b)) for a, b in links}
    for _ in range(200 * n):
        i, j = (int(x) for x in rng.integers(0, len(links), 2))
        (a, b), (c, d) = links[i], links[j]
        if rng.random() < 0.5:
            c, d = d, c
        one, other = (min(a, c), max(a, c)), (min(b, d), max(b, d))
        if len({a, b, c, d}) < 4 or one in have or other in have:
            continue
        have -= {(min(a, b), max(a, b)), (min(c, d), max(c, d))}
        have |= {one, other}
        links[i], links[j] = one, other
    return np.array(links, dtype=np.int32)


def random_graphs(n: int) -> float:
    """ln of the number of graphs in which every one of n named nodes has four links (Bender and Canfield)."""
    return math.lgamma(4 * n + 1) - math.lgamma(2 * n + 1) - 2 * n * math.log(2) - n * math.log(24) - 3.75


def sheets(n: int) -> float:
    """ln of the number of sheets in one piece on n named nodes: n!/8n for each way to fold a torus, and the Klein bottles besides."""
    ways, klein = WAYS_TO_FOLD.get(n) or (sum(d for d in range(1, n + 1) if n % d == 0), 0.37)
    return math.lgamma(n + 1) + math.log(ways / (8 * n) / (1 - klein))


def area(points: list[list[float]], n: int) -> tuple[np.ndarray, np.ndarray]:
    """(betas, area under the energy up to each), along a natural cubic spline. At beta 0 a random graph has (4-1)^4/8 squares."""
    x = np.array([0.0] + [p[0] for p in points])
    y = np.array([-6.0 * 81 / 8 / n] + [p[1] for p in points])
    h, count = np.diff(x), len(x)
    left, right = np.eye(count), np.zeros(count)
    for i in range(1, count - 1):
        left[i, i - 1:i + 2] = h[i - 1], 2 * (h[i - 1] + h[i]), h[i]
        right[i] = 6 * ((y[i + 1] - y[i]) / h[i] - (y[i] - y[i - 1]) / h[i - 1])
    bend = np.linalg.solve(left, right)
    pieces = h * (y[:-1] + y[1:]) / 2 - h ** 3 * (bend[:-1] + bend[1:]) / 24
    return x, np.concatenate(([0.0], np.cumsum(pieces)))


def ahead(points: list[list[float]], n: int) -> list[float]:
    """At each beta by how much a node the liquid is the more likely state (ln Z a node, liquid less sheet)."""
    x, below = area(points, n)
    return [(random_graphs(n) - n * a - sheets(n)) / n - 4.0 * b for b, a in zip(x.tolist(), below.tolist(), strict=True)][1:]


def melts_at(points: list[list[float]], n: int) -> float | None:
    """The beta at which liquid and sheet are level: between two points, or a short step past the last one on a straight line."""
    lead = ahead(points, n)
    for i in range(1, len(points)):
        if lead[i - 1] > 0 >= lead[i]:
            (a, low), (b, high) = points[i - 1][:2], points[i][:2]
            share = lead[i - 1] / (lead[i - 1] - lead[i])
            for _ in range(20):  # the gap changes along the step: a parabola in place of the straight line
                gap = 4 + low + (high - low) * share / 2
                share = min(1.0, lead[i - 1] / ((b - a) * gap)) if gap > 0 else share
            return a + (b - a) * share
    gap = 4 + points[-1][1]
    return points[-1][0] + lead[-1] / gap if 0 < lead[-1] < 0.12 and gap > 0.05 else None


def _at_any_beta(told: list, edges: np.ndarray, beta: float) -> list:
    given = list(told)  # the drawing engine is as exact below beta 3.75, where GSD does not use it (tools/check_draws.py)
    given[1], given[2], given[5] = len(edges), np.ascontiguousarray(edges, dtype=np.int32).reshape(-1), float(beta)
    return given


def liquid(n: int, seed: int, *, stop_file=None) -> dict:
    """The liquid cooled step by step until the sheet has overtaken it: at each beta [beta, mean energy a node, the drift between the two halves of what was averaged]."""
    began, rng, points, off = time.process_time(), np.random.default_rng([seed, n]), [], 0
    edges, last_told = shuffled(n, rng), D._given
    betas = [*WARM, *(round(1.0 + STEP * i, 2) for i in range(int((COLDEST - 1.0) / STEP) + 1))]
    total = 0.0
    try:
        for beta in betas:
            if stop_file is not None and os.path.exists(stop_file):
                return {"stopped": True}
            anchor = float(min(200, round(STIFF / beta))) if beta <= 2 else LAW["anchor"]
            law = {**LAW, "anchor": anchor, "beta": 4.0}
            spec, sweeps = laws.spec(law), sweeps_at(beta, n)
            D._given = lambda given, size, links, beta=beta: _at_any_beta(last_told(given, size, []), np.asarray(links), beta)
            start = E.configuration_energy(spec, n, sorted((min(a, b), max(a, b)) for a, b in edges.tolist()))
            got = D.run(spec, n, edges, (seed * 1000 + round(beta * 100)) ^ n << 40, moves_to=sweeps * n, marks=[sweeps * n * (0.5 + i / 400) for i in range(200)], stop_file=stop_file)
            if got["ended"] == "stopped":
                return {"stopped": True}
            edges, total = got["edges"], total + sweeps
            energy = np.array([start + row["energy_change"] for row in got["seen"]]) / n
            points.append([beta, round(float(energy.mean()), 5), round(float(energy[100:].mean() - energy[:100].mean()), 5)])
            if beta > 1.5 and (ahead(points, n)[-1] <= 0 or points[-1][1] < -3.93):
                break
    finally:
        D._given = last_told
    if len(points) > 3 and points[-1][1] < -3.93 and ahead(points, n)[-1] > 0:
        points.pop()  # it has become a sheet before the two were level: what it was before counts
    found = melts_at(points, n)
    return {"ended": "liquid", "melts": None if found is None else round(found, 4), "points": points, "sweeps": total, "changes": off, "work": 0, "cpu": round(time.process_time() - began, 3), "above": 0.0}
