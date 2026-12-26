from __future__ import annotations

import math


def slots_taken(runs: int, at_most: int, ending: float) -> float:
    return runs * (at_most if ending <= 0 else (1 - (1 - ending) ** at_most) / ending)


def seconds_until_free(cores: list[float], slots: float, each: float) -> float | None:
    if not cores:
        return None
    ahead = round(slots)
    if ahead <= 0 or each <= 0:
        return min(cores)
    early, late = min(cores), max(cores) + each * ahead
    while late - early > 0.05:
        middle = (early + late) / 2
        if sum(math.floor((middle - one) / each) + 1 for one in cores if one <= middle) > ahead:
            late = middle
        else:
            early = middle
    return late
