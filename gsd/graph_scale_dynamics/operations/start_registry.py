from __future__ import annotations

import math

PREFIX = "registry:"
DIAMOND = ((0, 0, 0), (0, 4, 4), (4, 0, 4), (4, 4, 0), (2, 2, 2), (2, 6, 6), (6, 2, 6), (6, 6, 2))
LAVES = ((1, 1, 1), (3, 7, 5), (7, 5, 3), (5, 3, 7), (5, 5, 5), (7, 3, 1), (3, 1, 7), (1, 7, 3))
ON, ON_FOR_LINES, OFF = "on", "on for laws that make a line", "registered, off"


def ring(n: int, seed: int = 0) -> list[tuple[int, int]] | None:
    del seed
    if n < 3:
        return None
    return sorted((min(i, (i + 1) % n), max(i, (i + 1) % n)) for i in range(n))


def four_cycles(n: int, seed: int = 0) -> list[tuple[int, int]] | None:
    del seed
    if n % 4 or n < 4:
        return None
    edges = set()
    for k in range(n // 4):
        a = 4 * k
        for u, v in ((a, a + 1), (a + 1, a + 2), (a + 2, a + 3), (a + 3, a)):
            edges.add((min(u, v), max(u, v)))
    return sorted(edges)


def ladder(n: int, seed: int = 0) -> list[tuple[int, int]] | None:
    del seed
    if n % 2 or n < 6:
        return None
    rungs = n // 2
    edges = set()
    for i in range(rungs):
        edges.add((2 * i, 2 * i + 1))
        for side in (0, 1):
            u, v = 2 * i + side, 2 * ((i + 1) % rungs) + side
            edges.add((min(u, v), max(u, v)))
    return sorted(edges)


def box(cells: int) -> tuple[int, int, int] | None:
    if cells < 8:
        return None
    best = None
    for a in range(2, round(cells ** (1 / 3)) + 2):
        if cells % a:
            continue
        for b in range(a, round(math.sqrt(cells // a)) + 2):
            if (cells // a) % b:
                continue
            c = cells // a // b
            if c < b:
                continue
            spread = c - a
            if best is None or spread < best[0]:
                best = (spread, (a, b, c))
    return None if best is None else best[1]


def crystal(n: int, basis, squared: int, degree: int) -> list[tuple[int, int]] | None:
    if n % len(basis):
        return None
    sides = box(n // len(basis))
    if sides is None or min(sides) < 2:
        return None
    period = tuple(8 * side for side in sides)
    where, ids = [], {}
    for cx in range(sides[0]):
        for cy in range(sides[1]):
            for cz in range(sides[2]):
                for b in basis:
                    point = ((b[0] + 8 * cx) % period[0], (b[1] + 8 * cy) % period[1], (b[2] + 8 * cz) % period[2])
                    ids[point] = len(where)
                    where.append(point)
    steps = [(dx, dy, dz) for dx in range(-3, 4) for dy in range(-3, 4) for dz in range(-3, 4)
             if dx * dx + dy * dy + dz * dz == squared]
    edges = set()
    for i, (x, y, z) in enumerate(where):
        for dx, dy, dz in steps:
            j = ids.get(((x + dx) % period[0], (y + dy) % period[1], (z + dz) % period[2]))
            if j is not None and j != i:
                edges.add((min(i, j), max(i, j)))
    counts = [0] * n
    for u, v in edges:
        counts[u] += 1
        counts[v] += 1
    return sorted(edges) if all(count == degree for count in counts) else None


def diamond(n: int, seed: int = 0) -> list[tuple[int, int]] | None:
    del seed
    return crystal(n, DIAMOND, 12, 4)


def laves(n: int, seed: int = 0) -> list[tuple[int, int]] | None:
    del seed
    return crystal(n, LAVES, 8, 3)


def from_the_table(family: str):
    def build(n: int, seed: int = 0):
        from graph_scale_dynamics.measurements.calibration import control_family_edges
        return control_family_edges(family, n, seed=seed)
    build.__name__ = family
    return build


STARTS = {
    "ring": {"builder": ring, "dimension": 1, "degree": 2, "local": "no squares, no triangles", "default": ON},
    "four_cycles": {"builder": four_cycles, "dimension": 0, "degree": 2, "local": "squares, in pieces",
                    "default": ON_FOR_LINES},
    "ladder": {"builder": ladder, "dimension": 1, "degree": 3, "local": "squares", "default": ON},
    "honeycomb": {"builder": from_the_table("periodic_honeycomb_lattice"), "dimension": 2, "degree": 3,
                  "local": "no squares, no triangles (hexagons)", "default": ON},
    "diamond": {"builder": diamond, "dimension": 3, "degree": 4, "local": "no squares, no triangles (hexagons)",
                "default": ON},
    "laves": {"builder": laves, "dimension": 3, "degree": 3, "local": "no squares, no triangles (decagons)",
              "default": OFF},
    "random_3_regular": {"builder": from_the_table("random_3_regular"), "dimension": None, "degree": 3,
                         "local": "random, locally a tree", "default": OFF},
}


def is_registered(family) -> bool:
    return isinstance(family, str) and family.startswith(PREFIX) and family[len(PREFIX):] in STARTS


def name_of(family: str) -> str:
    if not is_registered(family):
        raise ValueError(f"{family!r} is not a registered start's family")
    return family[len(PREFIX):]


def edges(family: str, n: int, *, seed: int = 0) -> list[tuple[int, int]] | None:
    return STARTS[name_of(family)]["builder"](int(n), int(seed))


def reaches(family: str, n: int) -> bool:
    try:
        return edges(family, n, seed=0) is not None
    except (ValueError, KeyError):
        return False
