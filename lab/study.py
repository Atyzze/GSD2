"""The Optimizations page: which setting of the degree-4 law makes its final state soonest, and how far each term can be moved before no torus or Klein bottle forms any more.

The study is one plan that asks for trials (lab/trial.py), waits for them, and goes on from what they show. Its steps are a generator: after a stop it is
simply run again from the beginning, finds all its earlier trials in the store, and is where it was. Nothing hangs on time, so the same depth always asks for the same trials.

A second plan, "by size", asks how the best temperature moves with N: first the temperature at which a sheet of each size melts (lab/melting.py), then how
soon seeds end at so many times that beta, on sizes from 64 to 256.

How fast a setting is: all sweeps its seeds spent, divided by the sheets they made. That is the mean time to a sheet, and it stays fair where some
seeds ran out of budget. Only ratios count: twice the square, overlap and anchor is half the temperature. So the overlap is the unit when terms are searched together.
"""
from __future__ import annotations

import json
import math
import os
import queue
import random
import signal
import threading
import time
import traceback

from . import laws, melting, trial

LAW = next(law for law in laws.BUILT_IN if law.get("control"))
TERMS = ("beta", "square", "overlap", "anchor", "swap")
SIZES, STARTS = (64, 256), trial.STARTS
SHEET, SHEETS = "sheet", 3  # a finished torus as the start, and how many of them say whether one lasts
LEFT_ALONE = {64: (1e6, 1e7), 256: (1e7, 1.5e8)}  # sweeps and work it is left to the law
BUDGET = {64: (3e8, 5e7), 256: (2e10, 3e9)}  # the sweeps and the work (trial.Engine.work) a trial may use: some thirty times the sweeps that the law as it is needs, and at most some seconds at 64 nodes and some minutes at 256
LIQUID, MELTED = "liquid", (64, 100, 144, 256, 1024, 4096)  # the disordered state as the start, and the sizes whose melting point is measured
GROWN, TIMES = (64, 100, 144, 196, 256), (1.0, 1.05, 1.1, 1.2, 1.3, 1.45, 1.65)  # sizes grown in the plan by size, and the betas there, in melting betas
LARGE = (1024, 4096)  # what the plan by size reckons ahead to
BY_SIZE = {"quick": (2, 6), "normal": (4, 16), "deep": (8, 60)}  # melting points a size, and seeds a start
BUDGET |= {100: (4e9, 4e8), 144: (1e10, 1e9), 196: (2e10, 2e9)}
STAYS, ALWAYS = 0.9, 1.0  # a setting counts where its sheet stands nine tenths of the time after it formed
FRESH = 1_000_000  # seeds from here on are used only to confirm what others chose
DEPTHS = {  # seeds a start: a first look, a second, a third, and to confirm
    "quick": {64: (6, 14, 40, 100), 256: (2, 4, 8, 12), "many": 24, "bisect": 2},
    "normal": {64: (10, 30, 80, 250), 256: (4, 8, 16, 40), "many": 48, "bisect": 3},
    "deep": {64: (20, 60, 200, 1000), 256: (8, 20, 50, 150), "many": 96, "bisect": 4},
}
BETAS = (2.4, 2.7, 3.0, 3.3, 3.6, 4.0, 4.5, 5.0, 6.0)
LADDER = {"square": (4.2, 4.6, 5.0, 5.5, 6.0, 6.5, 7.0, 7.5, 7.8), "overlap": (0.75, 0.8, 0.86, 0.92, 1.0, 1.1, 1.2, 1.3, 1.45), "anchor": (1.0, 2.0, 3.0, 4.0, 5.0, 7.0, 10.0, 15.0, 25.0), "swap": (0.0, 0.05, 0.15, 0.3, 0.45, 0.6, 0.75, 0.9)}
MAP_BETA = (2.0, 2.3, 2.6, 2.9, 3.3, 3.7, 4.2, 4.8, 5.5, 6.5)
MAP = {"square": (3.5, 4.0, 4.4, 4.8, 5.4, 6.0, 6.6, 7.2, 7.6, 8.0, 8.5), "anchor": (0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 5.0, 8.0, 13.0, 21.0, 34.0)}


def neat(value: float) -> float:
    return float(f"{float(value):.4g}")


def setting(plan: dict | None = None, **changes) -> dict:
    """The law with some of its terms changed, or with a temperature plan. A plan's beta is its own."""
    found = {term: neat(changes.get(term, LAW[term])) for term in TERMS}
    if plan:
        found["beta"] = None
        found["plan"] = {key: value if isinstance(value, str) else neat(value) for key, value in plan.items()}
    return found


def key(given: dict) -> str:
    return json.dumps(given, sort_keys=True)


def law_of(given: dict) -> dict:
    return {**{name: LAW[name] for name in ("id", "k")}, **{term: given[term] for term in TERMS if term != "beta"}, "beta": given["beta"]}


# ---- reckoning

def spent(one: dict) -> float:
    return one["hit"]["sweeps"] if one.get("hit") else one["sweeps"]


def cost(one: dict) -> float:
    return one["hit"]["cpu"] if one.get("hit") else one["cpu"]


def mean_time(found: list[dict], of=spent) -> float:
    made = sum(1 for one in found if one.get("hit"))
    return sum(of(one) for one in found) / made if made else math.inf


def stays(found: list[dict]) -> float:
    held = [one["stood"] for one in found if one.get("hit")]
    return sum(held) / len(held) if held else 0.0


def good(found: list[dict]) -> bool:
    return bool(found) and all(one.get("hit") for one in found) and stays(found) >= STAYS


def drawn_again(found: list[dict], reps: int = 400, of=spent) -> list[float]:
    """The mean time of `reps` samples drawn from these seeds with replacement."""
    rnd, values = random.Random(1), [(of(one), 1 if one.get("hit") else 0) for one in found]
    out = []
    for _ in range(reps):
        drawn = rnd.choices(values, k=len(values))
        made = sum(ok for _t, ok in drawn)
        out.append(sum(t for t, _ok in drawn) / made if made else math.inf)
    return out


def between(values: list[float]) -> tuple[float, float]:
    ordered = sorted(values)
    return ordered[int(0.025 * len(ordered))], ordered[min(len(ordered) - 1, int(0.975 * len(ordered)))]


def quantile(found: list[dict], share: float) -> float | None:
    ordered = sorted(one["hit"]["sweeps"] if one.get("hit") else math.inf for one in found)
    value = ordered[min(len(ordered) - 1, int(share * len(ordered)))]
    return None if value == math.inf else value


def how_it_failed(found: list[dict], sheets: list[dict]) -> str | None:
    """Why seeds end without a lasting sheet. "other": most of them lie lower than a sheet. Else a finished torus is left to the same setting: "hot" where it does not last, "cold" where it does, so that seeds only fail to get there."""
    lost = [one for one in found if not one.get("hit") or one["stood"] < 0.5]
    if lost and 2 * sum(one["above"] < -1e-6 for one in lost) > len(lost):
        return "other"
    if not sheets:
        return None
    return "hot" if sum(one["stood"] for one in sheets) / len(sheets) < 0.5 else "cold"


# ---- the plan

class Book:
    """The trials made so far: results by setting, size, start and seed."""

    def __init__(self):
        self.held: dict[tuple, dict[int, dict]] = {}
        self.version = 0

    def put(self, name: str, n: int, start: str, seed: int, result: dict) -> None:
        self.held.setdefault((name, n, start), {})[seed] = result
        self.version += 1

    def has(self, name: str, n: int, start: str, seed: int) -> bool:
        return seed in self.held.get((name, n, start), {})

    def found(self, given: dict, n: int, *, start: str | None = None, fresh: bool | None = None) -> list[dict]:
        name = key(given)
        return [result for one in ((start,) if start else STARTS) for seed, result in sorted(self.held.get((name, n, one), {}).items()) if fresh is None or (seed >= FRESH) == fresh]


class Asked:
    """The book as the plan may see it: of each setting only the seeds that the plan has asked for up to here. Without this a study that goes on after a stop would choose by results that came later, and choose otherwise."""

    def __init__(self, book: Book):
        self.book, self.count = book, {}

    def note(self, wanted: list[tuple]) -> None:
        for given, n, start, seed in wanted:
            if seed < FRESH:
                name = (key(given), n, start if start not in STARTS else "")
                self.count[name] = max(self.count.get(name, 0), seed + 1)

    def found(self, given: dict, n: int, *, start: str | None = None, fresh: bool | None = None) -> list[dict]:
        name = key(given)
        return [result for one in ((start,) if start else STARTS) for seed, result in sorted(self.book.held.get((name, n, one), {}).items())
                if (seed >= FRESH if fresh else seed < self.count.get((name, n, one if one not in STARTS else ""), 0))]


def asks(given: dict, n: int, seeds: int, first: int = 0) -> list[tuple]:
    return [(given, n, start, first + seed) for seed in range(seeds) for start in STARTS]


def alone(given: dict, n: int) -> list[tuple]:
    """A finished torus at this setting: does it last?"""
    return [] if given.get("plan") else [(given, n, SHEET, seed) for seed in range(SHEETS)]


def melts(book, given: dict, n: int) -> bool:
    """Not even a finished torus lasts: no seed needs to try."""
    sheets = book.found(given, n, start=SHEET, fresh=False)
    return bool(sheets) and sum(one["stood"] for one in sheets) / len(sheets) < 0.1


def halving(book: Book, n: int, candidates: list[dict], seeds: tuple[int, ...], keep: int = 3):
    """Each candidate gets a few seeds, the best third of them more, and so on. Returns the last ones, best first."""
    left = list(candidates)
    for at, count in enumerate(seeds):
        yield [ask for given in left for ask in asks(given, n, count)]
        left.sort(key=lambda given: rank(book.found(given, n, fresh=False)))
        left = left[:max(keep, math.ceil(len(left) / 3)) if at < len(seeds) - 1 else keep]
    return left


def rank(found: list[dict]) -> tuple:
    """For choosing: settings whose sheets do not last come after all others."""
    return (0 if stays(found) >= STAYS else 1, mean_time(found))


def fixed_temperatures(book: Book, sizes, depth: dict, note: dict):
    """The best single temperature at each size: a coarse row of nine, then finer steps around the best, with more seeds."""
    yield [ask for n in sizes for beta in BETAS for ask in alone(setting(beta=beta), n)]
    near = {n: [beta for beta in BETAS if not melts(book, setting(beta=beta), n)] for n in sizes}
    yield [ask for n in sizes for beta in near[n] for ask in asks(setting(beta=beta), n, depth[n][0])]
    for count in (1, 2):
        wanted = []
        for n in sizes:
            best = min(near[n], key=lambda beta: rank(book.found(setting(beta=beta), n, fresh=False)))
            at = near[n].index(best)
            low, high = near[n][max(0, at - 1)], near[n][min(len(near[n]) - 1, at + 1)]
            finer = [neat(math.sqrt(low * best)), neat(math.sqrt(best * high))]
            near[n] = sorted({*near[n], *finer})
            wanted += [ask for beta in {low, best, high, *finer} for ask in asks(setting(beta=beta), n, depth[n][count])]
        yield wanted
    yield [ask for n in sizes for beta in near[n] if not good(book.found(setting(beta=beta), n, fresh=False)) for ask in alone(setting(beta=beta), n)]
    for n in sizes:
        ordered = sorted(near[n], key=lambda beta: rank(book.found(setting(beta=beta), n, fresh=False)))
        note.setdefault("fixed", {})[str(n)] = ordered[0]
        sure = [beta for beta in near[n] if good(book.found(setting(beta=beta), n, fresh=False))]
        note.setdefault("quick", {})[str(n)] = min(sure or ordered[:1], key=lambda beta: mean_time(book.found(setting(beta=beta), n, fresh=False), cost))


def profiles(best: float, time_there: float) -> list[dict]:
    """Coolings to try, told in terms of the best fixed temperature and of the time a sheet takes there."""
    out = []
    for hot in (0.75, 0.88, 0.97):
        for cold in (1.05, 1.2, 1.45):
            for share in (0.1, 0.3, 1.0, 3.0):
                for kind in ("cool", "again"):
                    if kind == "again" or share >= 0.3:
                        out.append(setting({"kind": kind, "hot": best * hot, "cold": best * cold, "over": share * time_there, "shape": "log"}))
            out.append(setting({"kind": "again", "hot": best * hot, "cold": best * cold, "over": 0.03 * time_there, "shape": "log", "grow": 2.0}))
    return out


def cooling(book: Book, sizes, depth: dict, note: dict):
    """The best cooling at each size. First the ends and the length, then around the winner also its shape."""
    for n in sizes:
        best = note["fixed"][str(n)]
        there = mean_time(book.found(setting(beta=best), n, fresh=False))
        left = yield from halving(book, n, profiles(best, there), depth[n][:3], keep=2)
        around = []
        for one in left[:1]:
            plan = one["plan"]
            for change in ({"shape": "temperature"}, {"shape": "beta"}, {"over": plan["over"] * 1.8}, {"over": plan["over"] / 1.8}, {"hot": plan["hot"] * 0.94}, {"hot": plan["hot"] * 1.06}, {"cold": plan["cold"] * 0.94}, {"cold": plan["cold"] * 1.06}):
                if {**plan, **change}["hot"] < {**plan, **change}["cold"]:
                    around.append(setting({**plan, **change}))
        left = yield from halving(book, n, [*left, *around], depth[n][1:3], keep=1)
        note.setdefault("cooling", {})[str(n)] = left[0]


def duel(book: Book, sizes, depth: dict, note: dict, name: str, contenders):
    """The chosen ones again on fresh seeds, which had no say in choosing them."""
    note.setdefault("duels", {})[name] = {str(n): [[word, given] for word, given in contenders(n)] for n in sizes}
    yield [ask for n in sizes for _word, given in contenders(n) for ask in asks(given, n, depth[n][3], FRESH)]


def terms(book: Book, sizes, depth: dict, note: dict):
    """Each term alone up and down, at the best fixed temperature of that size."""
    wanted = []
    for n in sizes:
        for term, steps in LADDER.items():
            if n > 64 and term in ("square", "overlap"):  # these need the slower engine there
                steps = steps[1::2]
            for value in steps:
                wanted += asks(setting(beta=note["fixed"][str(n)], **{term: value}), n, depth[n][1 if n == 64 else 0])
    yield wanted
    yield [ask for name, n in dict.fromkeys((key(given), n) for given, n, _start, _seed in wanted) if not good(book.found(json.loads(name), n, fresh=False)) for ask in alone(json.loads(name), n)]


def together(book: Book, sizes, depth: dict, note: dict):
    """All terms at once: many settings drawn around the best temperature at the small size, halved to a few; those few, with their temperature moved, at the large one."""
    best, rnd, drawn = note["fixed"]["64"], random.Random(4), []
    cool = note["cooling"]["64"]["plan"]
    while len(drawn) < depth["many"]:
        square, anchor, swap = rnd.uniform(4.7, 7.4), math.exp(rnd.uniform(math.log(1.5), math.log(14))), rnd.uniform(0.0, 0.85)
        warmer = math.exp(rnd.uniform(math.log(0.8), math.log(1.3)))
        if rnd.random() < 0.35:
            drawn.append(setting({**cool, "hot": cool["hot"] * warmer, "cold": cool["cold"] * warmer}, square=square, anchor=anchor, swap=swap))
        else:
            drawn.append(setting(beta=best * warmer, square=square, anchor=anchor, swap=swap))
    left = yield from halving(book, 64, [setting(beta=best), note["cooling"]["64"], *drawn], depth[64][:3], keep=4)
    for _round in range(2):  # small steps around the best
        one, steps = left[0], []
        for term in ("square", "anchor", "swap"):
            for by in (0.88, 1.14):
                value = min(0.95, max(0.02, one[term]) * by) if term == "swap" else one[term] * by
                steps.append({**one, term: neat(value)})
        for by in (0.95, 1.05):
            steps.append({**one, "plan": {**one["plan"], "hot": neat(one["plan"]["hot"] * by), "cold": neat(one["plan"]["cold"] * by)}} if one.get("plan") else {**one, "beta": neat(one["beta"] * by)})
        left = yield from halving(book, 64, [*left, *steps], depth[64][1:3], keep=4)
    note.setdefault("best", {})["64"] = left[0]
    if 256 not in sizes:
        return
    up, longer = note["fixed"]["256"] / best, mean_time(book.found(setting(beta=note["fixed"]["256"]), 256, fresh=False)) / mean_time(book.found(setting(beta=best), 64, fresh=False))
    moved = [setting(beta=note["fixed"]["256"]), note["cooling"]["256"]]
    for one in left[:3]:
        for by in (0.95, 1.05):
            terms_of = {term: one[term] for term in ("square", "overlap", "anchor", "swap")}
            terms_of["anchor"] = max(1.0, round(one["anchor"]))
            if one.get("plan"):
                plan = one["plan"]
                moved.append(setting({**plan, "hot": plan["hot"] * up * by, "cold": plan["cold"] * up * by, "over": plan["over"] * longer}, **terms_of))
            else:
                moved.append(setting(beta=one["beta"] * up * by, **terms_of))
    left = yield from halving(book, 256, moved, depth[256][:3], keep=1)
    note["best"]["256"] = left[0]


def one_for_both(book: Book, sizes, depth: dict, note: dict):
    """One setting for both sizes: the smallest product of the two mean times. Fixed ones between the two best, and coolings that pass through both."""
    if len(sizes) < 2:
        return
    low, high = sorted(note["fixed"][str(n)] for n in sizes)
    both = [setting(beta=low * (high / low) ** share) for share in (0.0, 0.25, 0.5, 0.75, 1.0)] + [setting()]
    for n in sizes:
        one = note["best"][str(n)]
        both.append(one)
        both.append(note["cooling"][str(n)])
    shortest = mean_time(book.found(setting(beta=note["fixed"]["64"]), 64, fresh=False))
    for own in [{term: note["best"][str(n)][term] for term in ("square", "overlap", "anchor", "swap")} for n in sizes] + [{}]:
        own = {**own, **({"anchor": max(1.0, round(own["anchor"]))} if own else {})}
        for over in (0.3, 1.0):
            both.append(setting({"kind": "again", "hot": low * 0.88, "cold": high * 1.08, "over": over * shortest, "shape": "log", "grow": 2.0}, **own))
    both = [json.loads(name) for name in dict.fromkeys(key(one) for one in both)]

    def worth(given: dict) -> tuple:
        found = [book.found(given, n, fresh=False) for n in sizes]
        return (max(rank(one)[0] for one in found), math.prod(rank(one)[1] for one in found))
    for at in (0, 1, 2):
        yield [ask for given in both for n in sizes for ask in asks(given, n, depth[n][at])]
        both.sort(key=worth)
        both = both[:max(3, math.ceil(len(both) / 3))]
    note["both"] = both[0]


def breaking_points(book: Book, sizes, depth: dict, note: dict):
    """From the law as it is, one term at a time, up and down: how far it can be moved until some seed makes no lasting sheet within its budget. Steps of a quarter, then halved."""
    ends = {"beta": (1.0, 16.0), "square": (1.0, 40.0), "overlap": (0.05, 20.0), "anchor": (0.05, 400.0)}
    lines = [{"n": n, "term": term, "way": way, "holds": LAW[term], "breaks": None, "value": None, "left": depth["bisect"] if n == 64 else 1, "step": 0} for n in sizes for term in (*ends, "swap") for way in (-1, 1)]
    swaps = {-1: (0.1, 0.05, 0.02, 0.0), 1: (0.3, 0.5, 0.7, 0.9, 0.97)}
    note["breaking"] = lines
    while True:
        wanted, open_ones = [], []
        for line in lines:
            term, n = line["term"], line["n"]
            if line.get("ended"):
                continue
            if line["breaks"] is None:
                if term == "swap":
                    if line["step"] >= len(swaps[line["way"]]):
                        line["ended"] = "holds to the end"
                        continue
                    value = swaps[line["way"]][line["step"]]
                else:
                    value = neat(line["holds"] * 1.25 ** line["way"])
                    if term == "anchor" and n > 64:
                        value = float(max(1, round(value))) if round(value) != line["holds"] else line["holds"] + line["way"]
                    if not ends[term][0] <= value <= ends[term][1]:
                        line["ended"] = "holds to the end"
                        continue
            elif line["left"] > 0:
                line["left"] -= 1
                value = neat((line["holds"] + line["breaks"]) / 2 if term == "swap" else math.sqrt(line["holds"] * line["breaks"]))
            else:
                line["ended"] = "found"
                continue
            line["value"] = value
            open_ones.append(line)
            wanted += asks(setting(**{term: value}), n, depth[n][1])
        if not open_ones:
            return
        yield [ask for line in open_ones for ask in alone(setting(**{line["term"]: line["value"]}), line["n"])]
        yield [ask for ask in wanted if not melts(book, ask[0], ask[1])]
        for line in open_ones:
            found = book.found(setting(**{line["term"]: line["value"]}), line["n"], fresh=False)
            if not found:
                line["breaks"], line["how"], line["made"] = line["value"], "hot", 0.0
                continue
            if good(found):
                line["holds"], line["step"] = line["value"], line["step"] + 1
            else:
                line["breaks"], line["how"] = line["value"], how_it_failed(found, book.found(setting(**{line["term"]: line["value"]}), line["n"], start=SHEET))
                line["made"] = sum(1 for one in found if one.get("hit")) / len(found)


def map_cells() -> list[dict]:
    return [setting(beta=beta, **{term: value}) for term, values in MAP.items() for value in values for beta in MAP_BETA]


def map_asks(book, depth: dict) -> list[tuple]:
    """First whether a finished torus lasts there, then seeds where it does."""
    sheets = [ask for given in map_cells() for ask in alone(given, 64)]
    return sheets + [ask for given in map_cells() if book.found(given, 64, start=SHEET, fresh=False) and not melts(book, given, 64) for ask in asks(given, 64, max(3, depth[64][0] // 2))]


def the_map(book: Book, sizes, depth: dict, note: dict):
    """Temperature against square and against anchor at N=64: where the sheet forms and lasts."""
    yield [ask for given in map_cells() for ask in alone(given, 64)]
    yield map_asks(book, depth)


STAGES = (
    ("fixed", "Fixed temperatures", fixed_temperatures),
    ("cooling", "Cooling profiles", cooling),
    ("duel_temperature", "Best fixed against best cooling, on fresh seeds", lambda book, sizes, depth, note: duel(book, sizes, depth, note, "temperature", lambda n: [("law", setting()), ("quick", setting(beta=note["quick"][str(n)])), ("fixed", setting(beta=note["fixed"][str(n)])), ("cooling", note["cooling"][str(n)])])),
    ("terms", "Each term alone, up and down", terms),
    ("together", "All terms together", together),
    ("duel_best", "The best of all, on fresh seeds", lambda book, sizes, depth, note: duel(book, sizes, depth, note, "best", lambda n: [("best", note["best"][str(n)])])),
    ("both", "One setting for both sizes", one_for_both),
    ("duel_both", "That one, on fresh seeds", lambda book, sizes, depth, note: duel(book, sizes, depth, note, "both", lambda n: [("both", note["both"])]) if note.get("both") else iter(())),
    ("breaking", "Breaking points of the law as it is", breaking_points),
    ("map", "Map of temperature and terms", the_map),
)


def plan(book: Book, depth: dict, note: dict, sizes=SIZES, stages=STAGES):
    """The whole study: yields lists of trials it needs, and is resumed when they are there."""
    seen = Asked(book)
    for name, _title, stage in stages:
        note["stage"] = name
        for wanted in stage(seen, sizes, depth, note):
            seen.note(wanted)
            yield wanted
        note.setdefault("ended", []).append(name)
    note["stage"] = None


# ---- the plan by size

def melting_points(book, n: int) -> list[float]:
    return [one["melts"] for one in book.found(setting(), n, start=LIQUID, fresh=False) if one.get("melts")]


def line_of(points: dict[int, float]) -> tuple[float, float] | None:
    """beta = a + b ln(N/256) through the melting points, by least squares."""
    if len(points) < 2:
        return None
    x, y = [math.log(n / 256) for n in points], list(points.values())
    middle, height = sum(x) / len(x), sum(y) / len(y)
    b = sum((p - middle) * (q - height) for p, q in zip(x, y, strict=True)) / sum((p - middle) ** 2 for p in x)
    return height - b * middle, b


def melting_line(book) -> tuple[float, float] | None:
    return line_of({n: sum(found) / len(found) for n in MELTED if (found := melting_points(book, n))})


def cold_enough(line: tuple[float, float], n: int, times: float) -> dict:
    return setting(beta=times * (line[0] + line[1] * math.log(n / 256)))


def sheets_melt(book, _sizes, depth: dict, note: dict):
    yield [(setting(), n, LIQUID, seed) for n in MELTED for seed in range(depth["by_size"][0])]
    note["line"] = melting_line(book)


def grown_by_size(book, _sizes, depth: dict, note: dict):
    """Seeds at a few times the melting beta. Next to it only a few of them: those take long and mostly fail."""
    if note.get("line"):
        yield [ask for n in GROWN for times in TIMES for ask in asks(cold_enough(note["line"], n, times), n, max(1, depth["by_size"][1] // (4 if times < 1.08 else 1)))]


SIZE_STAGES = (("melting", "Where a sheet melts, by size", sheets_melt), ("grown", "How soon it forms, at so many times that \u03b2", grown_by_size))
PLANS = {"terms": STAGES, "size": SIZE_STAGES}


# ---- those who make the trials

HOLD = {64: 1.0, 100: 0.5, 144: 0.2, 196: 0.2, 256: 0.2}
AT_ONCE = {64: 6, 100: 2}  # trials handed to a worker together: one where nothing stands here


def hand(number: int, asked, told, stop_file: str) -> None:
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    os.environ["OMP_NUM_THREADS"] = os.environ["OPENBLAS_NUM_THREADS"] = "1"
    try:
        os.nice(6)
    except OSError:
        pass
    told.put(("ready", number, None))
    while True:
        try:
            jobs = asked.recv()
        except EOFError:
            return
        if jobs is None:
            return
        for given, n, start, seed in jobs:
            try:
                sweeps, work = LEFT_ALONE[n] if start == SHEET else BUDGET.get(n, (0, 0))
                found = melting.liquid(n, seed, stop_file=stop_file) if start == LIQUID else trial.lasting(law_of(given), n, seed, sweeps=sweeps, work=work, stop_file=stop_file) if start == SHEET else trial.trial(law_of(given), n, start, seed, given.get("plan"), sweeps=sweeps, work=work, hold=HOLD[n], stop_file=stop_file, curve=seed >= FRESH)
            except Exception as failed:  # noqa: BLE001
                found = {"failed": f"{type(failed).__name__}: {failed}"[:300], "where": traceback.format_exc()[-1500:]}
            told.put(("made", number, (given, n, start, seed, found)))
        told.put(("free", number, None))


class Study:
    """Runs the plan on worker processes of its own. While it runs, the ordinary runs of the lab keep only the cores it leaves them."""

    def __init__(self, store, context, data, cores: int):
        self.store, self.context, self.cores = store, context, cores
        store.do("CREATE TABLE IF NOT EXISTS trials (setting TEXT NOT NULL, n INTEGER NOT NULL, start TEXT NOT NULL, seed INTEGER NOT NULL, at REAL, result TEXT NOT NULL, PRIMARY KEY (setting, n, start, seed)) WITHOUT ROWID")
        self.stop_file = data / "tmp" / "study.stop"
        self.told = context.Queue()
        self.lock = threading.RLock()
        self.hands: dict[int, dict] = {}
        self.numbers, self.closing = 0, False
        self.asked = {"depth": "normal", "cores": cores, "on": False, "sizes": list(SIZES), "what": "terms", **(store.get("study") or {})}
        self.asked["on"] = False  # after a start of the lab it waits for a press, as the runs do
        self.book, self.failed, self.lately = Book(), [], []
        for row in store.ask("SELECT setting, n, start, seed, result FROM trials"):
            self.book.put(row["setting"], row["n"], row["start"], row["seed"], json.loads(row["result"]))
        self.note, self.plan, self.waiting, self.out, self.size = {}, None, [], {}, 0
        self.kept = (None, None)
        self._again()
        self.thread = threading.Thread(target=self._look_after, daemon=True)
        self.thread.start()

    # ---- what the page can do

    def set(self, given: dict) -> dict:
        """what ("terms" or "size"), depth, sizes, cores, on (True: start or go on, False: pause)"""
        with self.lock:
            sizes = [n for n in SIZES if n in [int(one) for one in given.get("sizes") or self.asked["sizes"]]]
            if 64 not in sizes:
                raise ValueError("the study begins at N = 64")
            depth = given["depth"] if given.get("depth") in DEPTHS else self.asked["depth"]
            what = given["what"] if given.get("what") in PLANS else self.asked["what"]
            if (depth, sizes, what) != (self.asked["depth"], self.asked["sizes"], self.asked["what"]):
                self.asked.update(depth=depth, sizes=sizes, what=what)
                self._again()
            if given.get("cores"):
                self.asked["cores"] = max(1, min(256, int(given["cores"])))
            if "on" in given:
                self.asked["on"] = bool(given["on"])
            self.store.put("study", self.asked)
        return dict(self.asked)

    def forget(self) -> dict:
        """Everything it found, thrown away."""
        with self.lock:
            if self.asked["on"] or self.hands:
                raise ValueError("pause the study first")
            self.store.do("DELETE FROM trials")
            self.book, self.failed = Book(), []
            self._again()
        return {"forgotten": True}

    def takes(self) -> int:
        """Cores the study wants of the lab just now."""
        return self.asked["cores"] if self.asked["on"] and self.note.get("stage") else 0

    # ---- the plan, kept going

    def _again(self) -> None:
        self.note, self.waiting = {}, []
        self.plan = plan(self.book, {**DEPTHS[self.asked["depth"]], "by_size": BY_SIZE[self.asked["depth"]]}, self.note, tuple(self.asked["sizes"]), PLANS[self.asked["what"]])
        self._on()

    def _lack(self, wanted: list[tuple]) -> list[tuple]:
        seen, out = set(), []
        for given, n, start, seed in wanted:
            name = (key(given), n, start, seed)
            if name not in seen and not self.book.has(*name):
                seen.add(name)
                out.append((given, n, start, seed))
        return out

    def _on(self) -> None:
        """To the next step that lacks trials."""
        while not self.waiting and self.plan is not None:
            try:
                wanted = next(self.plan)
            except StopIteration:
                self.plan = None
                return
            self.waiting = sorted(self._lack(wanted), key=lambda ask: (-ask[1], ask[3] % FRESH))  # the long ones first
            self.size = len(self.waiting)

    def _look_after(self) -> None:
        while not self.closing:
            try:
                self._turn()
            except Exception as failed:  # noqa: BLE001
                print("study:", type(failed).__name__, failed, flush=True)
                traceback.print_exc()
                time.sleep(2)

    def _turn(self) -> None:
        news = []
        try:
            news.append(self.told.get(timeout=0.1))
            while len(news) < 500:
                news.append(self.told.get_nowait())
        except queue.Empty:
            pass
        with self.lock:
            rows = []
            for kind, number, found in news:
                one = self.hands.get(number)
                if kind == "ready" and one:
                    one["free"] = True
                elif kind == "free" and one:
                    one["free"], one["jobs"] = True, {}
                elif kind == "made":
                    given, n, start, seed, result = found
                    name = (key(given), n, start, seed)
                    if one:
                        one["jobs"].pop(name, None)
                    if "failed" in result:
                        self.failed = [*self.failed[-20:], {"setting": given, "n": n, "start": start, "seed": seed, "error": result["failed"], "where": result["where"]}]
                        result = {"ended": "failed", "sweeps": BUDGET.get(n, (0, 0))[0], "changes": 0, "cpu": 0.0, "above": 0.0, "error": result["failed"]}
                    if not result.get("stopped"):
                        self.book.put(*name, result)
                        rows.append((*name, time.time(), json.dumps(result)))
                        self.lately = [*self.lately[-600:], (time.time(), result["cpu"])]
            if rows:
                self.store.many("INSERT OR REPLACE INTO trials (setting, n, start, seed, at, result) VALUES (?, ?, ?, ?, ?, ?)", rows)
                self.waiting = [ask for ask in self.waiting if not self.book.has(key(ask[0]), *ask[1:])]
            if not self.waiting:
                self._on()
            self._hands()

    def _hands(self) -> None:
        on = self.asked["on"] and self.plan is not None and not self.closing
        for number, one in list(self.hands.items()):
            if not one["process"].is_alive():
                del self.hands[number]
        if not on:
            if self.hands:
                self.stop_file.touch()
                for number, one in list(self.hands.items()):
                    if one["free"]:
                        one["pipe"].send(None)
                        one["process"].join(2)
                        del self.hands[number]
            return
        if self.stop_file.exists() and not self.hands:
            self.stop_file.unlink(missing_ok=True)
        if self.stop_file.exists():
            return
        while len(self.hands) < self.asked["cores"]:
            self.numbers += 1
            mine, theirs = self.context.Pipe()
            process = self.context.Process(target=hand, args=(self.numbers, theirs, self.told, str(self.stop_file)), daemon=True, name=f"lab-hand-{self.numbers}")
            process.start()
            theirs.close()
            self.hands[self.numbers] = {"process": process, "pipe": mine, "free": False, "jobs": {}}
        out = {name for one in self.hands.values() for name in one["jobs"]}
        left = iter([ask for ask in self.waiting if (key(ask[0]), *ask[1:]) not in out])
        spare = None
        for number, one in sorted(self.hands.items()):
            if not one["free"]:
                continue
            if number > 0 and len(self.hands) > self.asked["cores"]:
                one["pipe"].send(None)
                del self.hands[number]
                continue
            jobs = []
            for ask in left:
                jobs.append(ask)
                if len(jobs) >= AT_ONCE.get(ask[1], 1):
                    break
            if not jobs and self.asked["what"] == "terms":  # nothing left to begin in this step: a core that would idle draws the map, which is needed in any case
                if spare is None:
                    spare = iter([ask for ask in self._lack(map_asks(self.book, DEPTHS[self.asked["depth"]])) if (key(ask[0]), *ask[1:]) not in out])
                jobs = [ask for _at, ask in zip(range(3), spare)]
            if jobs:
                one["free"], one["jobs"] = False, {(key(ask[0]), *ask[1:]): True for ask in jobs}
                one["pipe"].send(jobs)

    def close(self) -> None:
        self.closing = True
        self.stop_file.touch()
        self.thread.join(5)
        until = time.time() + 20
        while time.time() < until and any(one["process"].is_alive() and not one["free"] for one in self.hands.values()):
            try:
                kind, number, _found = self.told.get(timeout=0.2)
                if kind == "free" and number in self.hands:
                    self.hands[number]["free"] = True
            except queue.Empty:
                pass
        for one in self.hands.values():
            one["process"].kill()

    # ---- what the page shows

    def point(self, given: dict, n: int, *, fresh: bool | None = None, most: int = 400) -> dict | None:
        found = self.book.found(given, n, fresh=fresh)
        if not found:
            if fresh or not melts(self.book, given, n):
                return None
            return {"setting": given, "seeds": 0, "made": 0, "stays": 0.0, **dict.fromkeys(("time", "low", "high", "half", "most", "changes", "cpu", "cpu_low", "cpu_high")), "shapes": {}, "how": "hot", "starts": {}}
        hits = [one for one in found if one.get("hit")]
        (low, high), (cpu_low, cpu_high) = between(drawn_again(found, most)), between(drawn_again(found, most, cost))
        shapes: dict[str, int] = {}
        for one in hits:
            shapes[one["hit"]["shape"]] = shapes.get(one["hit"]["shape"], 0) + 1

        def sound(value: float | None) -> float | None:
            return None if value is None or value == math.inf else float(f"{value:.4g}")
        return {"setting": given, "seeds": len(found), "made": len(hits), "stays": round(stays(found), 4), "time": sound(mean_time(found)), "low": sound(low), "high": sound(high), "half": sound(quantile(found, 0.5)), "most": sound(quantile(found, 0.9)),
                "changes": sound(mean_time(found, lambda one: one["hit"]["changes"] if one.get("hit") else one["changes"])), "cpu": sound(mean_time(found, cost)), "cpu_low": sound(cpu_low), "cpu_high": sound(cpu_high), "shapes": shapes, "how": None if good(found) else how_it_failed(found, self.book.found(given, n, start=SHEET)),
                "starts": {start: sound(mean_time(self.book.found(given, n, start=start, fresh=fresh))) for start in STARTS if self.book.found(given, n, start=start, fresh=fresh)}}

    def against(self, one: dict, other: dict, n: int, of=spent) -> dict | None:
        """How many times sooner `one` is than `other`, on fresh seeds, with a 95% range."""
        a, b = self.book.found(one, n, fresh=True), self.book.found(other, n, fresh=True)
        if not a or not b or mean_time(a) == math.inf or mean_time(b) == math.inf:
            return None
        low, high = between([y / x if x and x != math.inf and y != math.inf else 0.0 for x, y in zip(drawn_again(a, 2000, of), random.Random(2).sample(drawn_again(b, 2000, of), 2000), strict=True)])
        return {"times": float(f"{mean_time(b, of) / mean_time(a, of):.3g}"), "low": float(f"{low:.3g}"), "high": float(f"{high:.3g}")}

    def told_now(self) -> dict:
        with self.lock:
            version, asked, note = self.book.version, dict(self.asked), json.loads(json.dumps(self.note))
            busy = sum(not one["free"] for one in self.hands.values())
            left, size, over = len(self.waiting), self.size, self.plan is None
        lately = [at for at, _cpu in self.lately if time.time() - at < 60]
        ended = note.get("ended", [])
        state = {**asked, "busy": busy, "left": left, "size": size, "over": over, "a_minute": len(lately), "trials": sum(len(found) for found in self.book.held.values()), "budget": {str(n): BUDGET[n] for n in SIZES},
                 "stages": [{"name": name, "title": title, "is": "done" if name in ended else "now" if name == note.get("stage") else "next"} for name, title, _go in PLANS[asked["what"]]], "failed": self.failed[-5:],
                 "depths": {name: {str(n): one[n] for n in SIZES} for name, one in DEPTHS.items()}, "by_size": BY_SIZE}
        if asked["what"] == "size":
            return {"state": state, "size": self._by_size(note)}
        mark = (version // 25 if asked["on"] else version, note.get("stage"), tuple(ended), asked["depth"], tuple(asked["sizes"]))
        if self.kept[0] != mark or (version != self.kept[2] and time.time() - self.kept[3] > 20):
            self.kept = (mark, self._reckoned(note), version, time.time())
        return {"state": state, **self.kept[1]}

    def _reckoned(self, note: dict) -> dict:
        out: dict = {"law": {}, "fixed": {}, "cooling": {}, "duels": {}, "terms": {}, "breaking": note.get("breaking") or [], "map": None, "note": {name: note.get(name) for name in ("fixed", "quick", "cooling", "best", "both")}}
        with self.lock:
            tried = {n: [json.loads(name) for name in {name for name, size, _start in self.book.held if size == n}] for n in SIZES}
        for n in SIZES:
            plain = [one for one in tried[n] if not one.get("plan") and all(one[term] == LAW[term] for term in TERMS if term != "beta")]
            out["fixed"][str(n)] = sorted(filter(None, (self.point(one, n) for one in plain)), key=lambda one: one["setting"]["beta"])
            cooled = [one for one in tried[n] if one.get("plan") and all(one[term] == LAW[term] for term in TERMS if term != "beta")]
            found = sorted(filter(None, (self.point(one, n, most=120) for one in cooled)), key=lambda one: (one["stays"] < STAYS, one["time"] or math.inf))
            out["cooling"][str(n)] = {"tried": len(found), "best": found[:40]}
            out["law"][str(n)] = self.point(setting(), n)
            if note.get("fixed", {}).get(str(n)):
                beta, lines = note["fixed"][str(n)], {}
                for term in ("square", "overlap", "anchor", "swap"):
                    points = [point for point in (self.point(one, n) for one in tried[n] if not one.get("plan") and one["beta"] == beta and all(one[other] == LAW[other] for other in TERMS if other not in ("beta", term))) if point]
                    if len(points) > 1:
                        lines[term] = sorted(points, key=lambda one: one["setting"][term])
                out["terms"][str(n)] = lines
        for name, by_size in (note.get("duels") or {}).items():
            out["duels"][name] = {}
            for n, contenders in by_size.items():
                rows = []
                for word, given in contenders:
                    point = self.point(given, int(n), fresh=True)
                    if point:
                        rows.append({"word": word, **point, "sooner": self.against(given, setting(), int(n)), "quicker": self.against(given, setting(), int(n), cost)})
                out["duels"][name][n] = rows
        first = (note.get("duels") or {}).get("temperature") or {}
        out["gain"] = {n: self.against(next(given for word, given in both if word == "cooling"), next(given for word, given in both if word == "fixed"), int(n)) for n, both in first.items()}
        cells = {}
        for term, values in MAP.items():
            rows = []
            for value in values:
                row = []
                for beta in MAP_BETA:
                    found = self.book.found(setting(beta=beta, **{term: value}), 64)
                    held = [one for one in found if one.get("hit") and one["stood"] >= 0.5]
                    row.append(({"seeds": 0, "share": 0.0, "time": None, "how": "hot"} if melts(self.book, setting(beta=beta, **{term: value}), 64) else None) if not found else {"seeds": len(found), "share": round(len(held) / len(found), 3), "time": None if mean_time(found) == math.inf else float(f"{mean_time(found):.3g}"), "how": None if len(held) == len(found) else how_it_failed(found, self.book.found(setting(beta=beta, **{term: value}), 64, start=SHEET))})
                rows.append(row)
            cells[term] = {"values": values, "rows": rows}
        out["map"] = {"betas": MAP_BETA, "terms": cells}
        return out

    def _by_size(self, note: dict) -> dict:
        """Melting points and the line through them; times to a sheet against beta over the melting beta; and what follows for the large sizes."""
        melted = {n: found for n in MELTED if (found := sorted(melting_points(self.book, n)))}
        line = note.get("line") or melting_line(self.book)
        out: dict = {"law": LAW["beta"], "melting": [{"n": n, "beta": round(sum(found) / len(found), 3), "low": found[0], "high": found[-1], "seeds": len(found)} for n, found in melted.items()], "line": line, "grown": [], "ahead": []}
        if not line:
            return out
        rows = {(n, times): point for n in GROWN for times in TIMES if (point := self.point(cold_enough(line, n, times), n))}
        out["grown"] = [{"n": n, "times": times, **point} for (n, times), point in rows.items()]
        sound = {times: [rows[n, times] for n in GROWN] for times in TIMES if all((n, times) in rows and rows[n, times]["time"] and rows[n, times]["made"] == rows[n, times]["seeds"] for n in GROWN)}
        if sound:  # the best number of melting betas for all sizes together, by processor time; and how the times grow with N there
            best = min(sound, key=lambda times: math.prod(point["cpu"] for point in sound[times]))
            out["best"], cost_line, time_line = best, *(line_of({n: math.log(max(1e-9, point[of])) for n, point in zip(GROWN, sound[best], strict=True)}) for of in ("cpu", "time"))
            out["grows"] = {"cpu": round(cost_line[1], 2), "time": round(time_line[1], 2)}
            out["ahead"] = [{"n": n, "melts": round(line[0] + line[1] * math.log(n / 256), 2), "beta": round(best * (line[0] + line[1] * math.log(n / 256)), 2), "time": float(f"{math.exp(time_line[0] + time_line[1] * math.log(n / 256)):.2g}"), "cpu": float(f"{math.exp(cost_line[0] + cost_line[1] * math.log(n / 256)):.2g}"), "grown": n in GROWN} for n in sorted({*GROWN, *LARGE})]
        return out

    def ways_down(self, n: int) -> list[dict]:
        """The energy of the fresh seeds of the law, the best fixed temperature and the best cooling, as they came down: the middle seed at each moment."""
        out = []
        for word, given in ((self.note.get("duels") or {}).get("temperature") or {}).get(str(n), []):
            if word == "quick":
                continue
            curves = [one["curve"] for one in self.book.found(given, n, fresh=True) if one.get("curve")]
            if len(curves) < 4:
                continue
            marks = sorted({at for curve in curves for at, _energy in curve})
            level = float(-LAW["square"] + 2 * LAW["overlap"])
            held = [dict(curve) for curve in curves]
            path = []
            for mark in marks:
                values = sorted(curve.get(mark, level) - level for curve in held)  # a seed that has ended lies at the lowest
                path.append([mark, round(max(0.0, values[len(values) // 2]), 4), round(max(0.0, values[len(values) // 10]), 4), round(max(0.0, values[(9 * len(values)) // 10]), 4)])
            out.append({"word": word, "setting": given, "path": path})
        return out


__all__ = ["BUDGET", "DEPTHS", "LAW", "STAGES", "Study", "plan", "setting"]
