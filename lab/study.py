"""The Optimizations page: which setting of the degree-4 law makes its final state soonest, how that moves with the size, and how far each term can be moved before no torus or Klein bottle forms any more.

The study is one plan that asks for trials (lab/trial.py), waits for them, and goes on from what they show. Its steps are a generator: after a stop it is
simply run again from the beginning, finds all its earlier trials in the store, and is where it was. Nothing hangs on time, so the same depth always asks for the same trials.

There are two plans. "By size" checks the coupling of beta to N (laws.coupled) at N = 64, 256 and 1,024: whether a little warmer or colder is sooner, and whether a
cooling on the way beats that one temperature. Then it measures where a sheet of each size melts (lab/melting.py). "Terms" moves the other terms of the law, at N = 64 and 256.

A trial ends on the move that reaches the lowest energy. What a finished sheet does afterwards is not looked at.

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

LAW = laws.CONTROL
TERMS = ("beta", "square", "overlap", "anchor", "swap")
SIZES, STARTS = (64, 256), trial.STARTS
SHEET, SHEETS = "sheet", 3  # a finished torus as the start, and how many of them say whether one lasts
LEFT_ALONE = {64: (1e6, 1e7), 256: (1e7, 1.5e8)}  # sweeps and work it is left to the law
BUDGET = {64: (3e8, 5e7), 256: (2e10, 3e9)}  # the sweeps and the work (trial.Engine.work) a trial may use: some thirty times the sweeps that the law as it is needs, and at most some seconds at 64 nodes and some minutes at 256
LIQUID, MELTED = "liquid", (64, 100, 144, 256, 1024, 4096)  # the disordered state as the start, and the sizes whose melting point is measured
SMALL, LARGE, AHEAD = (64, 256), (1024,), (4096,)  # sizes grown in the plan by size, and the one it reckons ahead to
TIMES = {64: (0.88, 0.92, 0.96, 1.0, 1.04, 1.08, 1.15, 1.25), 256: (0.92, 0.96, 1.0, 1.04, 1.08, 1.15), 1024: (0.96, 1.0, 1.04, 1.08)}  # the betas there, in coupled betas
COOLINGS = {  # hot and cold in coupled betas; how long, in times a sheet takes at the coupled beta
    "once": {"kind": "cool", "hot": 0.9, "cold": 1.12, "over": 1.0, "shape": "log"},
    "once, slowly": {"kind": "cool", "hot": 0.9, "cold": 1.12, "over": 3.0, "shape": "log"},
    "again and again": {"kind": "again", "hot": 0.9, "cold": 1.12, "over": 0.3, "shape": "log"},
    "again, ever longer": {"kind": "again", "hot": 0.95, "cold": 1.05, "over": 0.03, "shape": "log", "grow": 2.0},
    "warmed instead": {"kind": "cool", "hot": 1.15, "cold": 0.96, "over": 0.5, "shape": "log"},
}
BY_SIZE = {  # melting points a size; then by size: seeds a start at each temperature and profile, and fresh seeds a start for the last comparison
    "quick": {"melting": 2, "seeds": {64: 12, 256: 4, 1024: 2}, "fresh": {64: 40, 256: 8, 1024: 3}},
    "normal": {"melting": 3, "seeds": {64: 40, 256: 10, 1024: 3}, "fresh": {64: 150, 256: 24, 1024: 6}},
    "deep": {"melting": 6, "seeds": {64: 200, 256: 40, 1024: 8}, "fresh": {64: 600, 256: 100, 1024: 16}},
}
BUDGET[1024] = (2e12, 1.4e11)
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


def good(found: list[dict]) -> bool:
    return bool(found) and all(one.get("hit") for one in found)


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
    """Why seeds do not reach the sheet. "other": most of them lie lower. Else a finished torus is left to the same setting: "hot" where it falls apart, "cold" where it lasts, so that seeds only fail to get there."""
    lost = [one for one in found if not one.get("hit")]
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
    """For choosing: the shortest mean time to a sheet."""
    return (0, mean_time(found))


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
    while len(drawn) < depth["many"]:
        square, anchor, swap = rnd.uniform(4.7, 7.4), math.exp(rnd.uniform(math.log(1.5), math.log(14))), rnd.uniform(0.0, 0.85)
        warmer = math.exp(rnd.uniform(math.log(0.8), math.log(1.3)))
        drawn.append(setting(beta=best * warmer, square=square, anchor=anchor, swap=swap))
    left = yield from halving(book, 64, [setting(beta=best), *drawn], depth[64][:3], keep=4)
    for _round in range(2):  # small steps around the best
        one, steps = left[0], []
        for term in ("square", "anchor", "swap"):
            for by in (0.88, 1.14):
                value = min(0.95, max(0.02, one[term]) * by) if term == "swap" else one[term] * by
                steps.append({**one, term: neat(value)})
        for by in (0.95, 1.05):
            steps.append({**one, "beta": neat(one["beta"] * by)})
        left = yield from halving(book, 64, [*left, *steps], depth[64][1:3], keep=4)
    note.setdefault("best", {})["64"] = left[0]
    if 256 not in sizes:
        return
    up = note["fixed"]["256"] / best
    moved = [setting(beta=note["fixed"]["256"])]
    for one in left[:3]:
        for by in (0.95, 1.05):
            terms_of = {term: one[term] for term in ("square", "overlap", "anchor", "swap")}
            terms_of["anchor"] = max(1.0, round(one["anchor"]))
            moved.append(setting(beta=one["beta"] * up * by, **terms_of))
    left = yield from halving(book, 256, moved, depth[256][:3], keep=1)
    note["best"]["256"] = left[0]


def breaking_points(book: Book, sizes, depth: dict, note: dict):
    """From the law as it is, one term at a time, up and down: how far it can be moved until some seed makes no sheet within its budget. Steps of a quarter, then halved."""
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
    ("duel_temperature", "The best of them, on fresh seeds", lambda book, sizes, depth, note: duel(book, sizes, depth, note, "temperature", lambda n: [("law", setting()), ("quick", setting(beta=note["quick"][str(n)])), ("fixed", setting(beta=note["fixed"][str(n)]))])),
    ("terms", "Each term alone, up and down", terms),
    ("together", "All terms together", together),
    ("duel_best", "The best of all, on fresh seeds", lambda book, sizes, depth, note: duel(book, sizes, depth, note, "best", lambda n: [("best", note["best"][str(n)])])),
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
    """a + b ln(N/256) through the points, by least squares."""
    if len(points) < 2:
        return None
    x, y = [math.log(n / 256) for n in points], list(points.values())
    middle, height = sum(x) / len(x), sum(y) / len(y)
    b = sum((p - middle) * (q - height) for p, q in zip(x, y, strict=True)) / sum((p - middle) ** 2 for p in x)
    return height - b * middle, b


def near_the_coupling(n: int, times: float) -> dict:
    return setting(beta=times * laws.coupled(n))


def sheets_melt(book, _sizes, depth: dict, note: dict):
    yield [(setting(), n, LIQUID, seed) for n in MELTED for seed in range(depth["by_size"]["melting"])]


def grown(sizes):
    def go(book, _sizes, depth: dict, note: dict):
        """Seeds at the coupled beta and a little warmer and colder."""
        yield [ask for n in sizes for times in TIMES[n] for ask in asks(near_the_coupling(n, times), n, depth["by_size"]["seeds"][n])]
    return go


def cooled(n: int, name: str, there: float) -> dict:
    """One of the coolings, told for this size."""
    told = COOLINGS[name]
    return setting({**told, "hot": told["hot"] * laws.coupled(n), "cold": told["cold"] * laws.coupled(n), "over": told["over"] * there})


def cooling_against_one(sizes):
    def go(book, _sizes, depth: dict, note: dict):
        """The same few coolings at every size, told by its coupled beta and by the time a sheet takes there; then the best of them and the coupled beta itself on fresh seeds, which had no say in choosing."""
        chosen = {}
        for n in sizes:
            there = mean_time(book.found(near_the_coupling(n, 1.0), n, fresh=False))
            if there < math.inf:
                chosen[n] = {name: cooled(n, name, neat(there)) for name in COOLINGS}
        yield [ask for n, all_ in chosen.items() for given in all_.values() for ask in asks(given, n, depth["by_size"]["seeds"][n])]
        for n, all_ in chosen.items():
            name = min(all_, key=lambda one: rank(book.found(all_[one], n, fresh=False)))
            note.setdefault("compared", {})[str(n)] = {"fixed": near_the_coupling(n, 1.0), "name": name, "cooling": all_[name], "all": all_}
        yield [ask for n in chosen for word in ("fixed", "cooling") for ask in asks(note["compared"][str(n)][word], n, depth["by_size"]["fresh"][n], FRESH)]
    return go


SIZE_STAGES = (("grown", "Around the coupled \u03b2, N = 64 and 256", grown(SMALL)), ("cooled", "Cooling against it, N = 64 and 256", cooling_against_one(SMALL)),
               ("grown_large", "Around the coupled \u03b2, N = 1,024", grown(LARGE)), ("cooled_large", "Cooling against it, N = 1,024", cooling_against_one(LARGE)),
               ("melting", "Where a sheet melts, by size", sheets_melt))
PLANS = {"size": SIZE_STAGES, "terms": STAGES}


# ---- those who make the trials

AT_ONCE = {64: 6}  # trials handed to a worker together: one where nothing stands here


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
        for given, n, start, seed, state in jobs:
            try:
                sweeps, work = LEFT_ALONE[n] if start == SHEET else BUDGET.get(n, (0, 0))
                found = melting.liquid(n, seed, stop_file=stop_file) if start == LIQUID else trial.lasting(law_of(given), n, seed, sweeps=sweeps, work=work, stop_file=stop_file) if start == SHEET else trial.trial(law_of(given), n, start, seed, given.get("plan"), sweeps=sweeps, work=work, stop_file=stop_file, curve=seed >= FRESH, state=state)
            except Exception as failed:  # noqa: BLE001
                found = {"failed": f"{type(failed).__name__}: {failed}"[:300], "where": traceback.format_exc()[-1500:]}
            told.put(("made", number, (given, n, start, seed, found)))
        told.put(("free", number, None))


class Study:
    """Runs the plan on worker processes of its own. While it runs, the ordinary runs of the lab keep only the cores it leaves them."""

    def __init__(self, store, context, data, cores: int):
        self.store, self.context, self.cores = store, context, cores
        store.do("CREATE TABLE IF NOT EXISTS halfway (setting TEXT NOT NULL, n INTEGER NOT NULL, start TEXT NOT NULL, seed INTEGER NOT NULL, state TEXT NOT NULL, PRIMARY KEY (setting, n, start, seed)) WITHOUT ROWID")  # trials that were stopped on their way
        store.do("CREATE TABLE IF NOT EXISTS trials (setting TEXT NOT NULL, n INTEGER NOT NULL, start TEXT NOT NULL, seed INTEGER NOT NULL, at REAL, result TEXT NOT NULL, PRIMARY KEY (setting, n, start, seed)) WITHOUT ROWID")
        self.stop_file = data / "tmp" / "study.stop"
        self.told = context.Queue()
        self.lock = threading.RLock()
        self.hands: dict[int, dict] = {}
        self.numbers, self.closing = 0, False
        self.asked = {"depth": "normal", "cores": cores, "on": False, "sizes": list(SIZES), "what": "size", **(store.get("study") or {})}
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
        """Everything found, thrown away: that of both studies, which share their trials."""
        with self.lock:
            if self.asked["on"] or self.hands:
                raise ValueError("pause the study first")
            self.store.do("DELETE FROM trials")
            self.store.do("DELETE FROM halfway")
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
            first = 1 if self.asked["what"] == "size" else -1  # by size: the small ones first, they show something within seconds; else the long ones, which then do not wait for each other at the end
            self.waiting = sorted(self._lack(wanted), key=lambda ask: (first * ask[1], ask[3] % FRESH))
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
                    if result.get("stopped") and result.get("state"):
                        self.store.do("INSERT OR REPLACE INTO halfway (setting, n, start, seed, state) VALUES (?, ?, ?, ?, ?)", *name, json.dumps(result["state"]))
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
                one["pipe"].send([(*ask, self._halfway(ask)) for ask in jobs])

    def _halfway(self, ask: tuple) -> dict | None:
        """What a trial had come to when it was stopped."""
        kept = self.store.ask("SELECT state FROM halfway WHERE setting=? AND n=? AND start=? AND seed=?", key(ask[0]), *ask[1:])
        if kept:
            self.store.do("DELETE FROM halfway WHERE setting=? AND n=? AND start=? AND seed=?", key(ask[0]), *ask[1:])
        return json.loads(kept[0]["state"]) if kept else None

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
            return {"setting": given, "seeds": 0, "made": 0, **dict.fromkeys(("time", "low", "high", "half", "most", "changes", "cpu", "cpu_low", "cpu_high")), "shapes": {}, "how": "hot", "starts": {}}
        hits = [one for one in found if one.get("hit")]
        (low, high), (cpu_low, cpu_high) = between(drawn_again(found, most)), between(drawn_again(found, most, cost))
        shapes: dict[str, int] = {}
        for one in hits:
            shapes[one["hit"]["shape"]] = shapes.get(one["hit"]["shape"], 0) + 1

        def sound(value: float | None) -> float | None:
            return None if value is None or value == math.inf else float(f"{value:.4g}")
        return {"setting": given, "seeds": len(found), "made": len(hits), "time": sound(mean_time(found)), "low": sound(low), "high": sound(high), "half": sound(quantile(found, 0.5)), "most": sound(quantile(found, 0.9)),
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
                 "stages": [{"name": name, "title": title, "is": "done" if name in ended else "now" if name == note.get("stage") else "next"} for name, title, _go in PLANS[asked["what"]]], "failed": [{key: value for key, value in one.items() if key != "where"} for one in self.failed[-5:]],
                 "depths": {name: {str(n): one[n] for n in SIZES} for name, one in DEPTHS.items()}, "by_size": BY_SIZE}
        if asked["what"] == "size":
            return {"state": state, "size": self._by_size(note)}
        mark = (version // 25 if asked["on"] else version, note.get("stage"), tuple(ended), asked["depth"], tuple(asked["sizes"]))
        if self.kept[0] != mark or (version != self.kept[2] and time.time() - self.kept[3] > 20):
            self.kept = (mark, self._reckoned(note), version, time.time())
        return {"state": state, **self.kept[1]}

    def _reckoned(self, note: dict) -> dict:
        out: dict = {"law": {}, "fixed": {}, "duels": {}, "terms": {}, "breaking": note.get("breaking") or [], "map": None, "note": {name: note.get(name) for name in ("fixed", "quick", "best")}}
        with self.lock:
            tried = {n: [json.loads(name) for name in {name for name, size, _start in self.book.held if size == n}] for n in SIZES}
        for n in SIZES:
            plain = [one for one in tried[n] if not one.get("plan") and all(one[term] == LAW[term] for term in TERMS if term != "beta")]
            out["fixed"][str(n)] = sorted(filter(None, (self.point(one, n) for one in plain)), key=lambda one: one["setting"]["beta"])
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
        cells = {}
        for term, values in MAP.items():
            rows = []
            for value in values:
                row = []
                for beta in MAP_BETA:
                    found = self.book.found(setting(beta=beta, **{term: value}), 64)
                    held = [one for one in found if one.get("hit")]
                    row.append(({"seeds": 0, "share": 0.0, "time": None, "how": "hot"} if melts(self.book, setting(beta=beta, **{term: value}), 64) else None) if not found else {"seeds": len(found), "share": round(len(held) / len(found), 3), "time": None if mean_time(found) == math.inf else float(f"{mean_time(found):.3g}"), "how": None if len(held) == len(found) else how_it_failed(found, self.book.found(setting(beta=beta, **{term: value}), 64, start=SHEET))})
                rows.append(row)
            cells[term] = {"values": values, "rows": rows}
        out["map"] = {"betas": MAP_BETA, "terms": cells}
        return out

    def _by_size(self, note: dict) -> dict:
        """Times to a sheet around the coupled beta; the few coolings against it; melting points; and what follows for a larger size."""
        melted = {n: found for n in MELTED if (found := sorted(melting_points(self.book, n)))}
        out: dict = {"law": LAW["beta"], "coupled": {"a": laws.COUPLED[0], "b": laws.COUPLED[1], "at": {str(n): laws.coupled(n) for n in laws.RUNGS}}, "grown": [], "ahead": [], "compared": [],
                     "melting": [{"n": n, "beta": round(sum(found) / len(found), 3), "low": found[0], "high": found[-1], "seeds": len(found)} for n, found in melted.items()], "melts": {str(n): round(beta, 2) for n, beta in laws.MELTS.items()}}
        out["grown"] = [{"n": n, "times": times, **point} for n in (*SMALL, *LARGE) for times in TIMES[n] if (point := self.point(near_the_coupling(n, times), n))]
        there = {row["n"]: row for row in out["grown"] if row["times"] == 1.0 and row["time"]}
        if len(there) > 1:
            dear, long_ = (line_of({n: math.log(max(1e-9, row[of])) for n, row in there.items()}) for of in ("cpu", "time"))
            out["grows"] = {"cpu": round(dear[1], 2), "time": round(long_[1], 2)}
            out["ahead"] = [{"n": n, "beta": laws.coupled(n), **{of: float(f"{math.exp(a + b * math.log(n / 256)):.2g}") for of, (a, b) in (("cpu", dear), ("time", long_))}} for n in (*LARGE, *AHEAD) if n not in there]
        for n, told in sorted((note.get("compared") or {}).items(), key=lambda row: int(row[0])):
            size = int(n)
            tried = [{"name": name, **point} for name, given in told["all"].items() if (point := self.point(given, size, fresh=False))]
            pair = {word: self.point(told[word], size, fresh=True) for word in ("fixed", "cooling")}
            out["compared"].append({"n": size, "name": told["name"], "tried": tried, **pair, "sooner": self.against(told["cooling"], told["fixed"], size), "quicker": self.against(told["cooling"], told["fixed"], size, cost)})
        return out

    def ways_down(self, n: int) -> list[dict]:
        """The energy of the fresh seeds of the law and of the best fixed temperature, as they came down: the middle seed at each moment."""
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
