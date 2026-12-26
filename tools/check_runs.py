"""Is a run what the lab says it is, on the engines it uses now?  uv run python tools/check_runs.py
1. Every change the engines tell of is made again here, one by one, from the graph it began with (the empty one, or a random one with as many links as its seed drew): it must lead to the graph the run ended in, the number of
   changes must be the one the lab counted, the lowest energy must be reached by the last change and by none before it, and every frame of the film
   must be the graph, and its energy, at exactly that move. Where a plain engine makes the first sweeps (degree 6, degree 4 at 64 nodes, and graphs that
   begin with nine links or more at a node) those changes are not told: there every frame must have the energy it tells, the first be the graph the run
   began with but for the moves made, and the last the graph it ended in.
2. A run that is stopped again and again and goes on, and one that is not filmed, must be the run that was left alone.
3. The sampler (gsd/.../babe_late.py) must make every move of a graph at the chance GSD's quiet engine gives it."""
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np  # noqa: E402

from lab import film, laws, runner  # noqa: E402
from graph_scale_dynamics.engine import engine as E  # noqa: E402
from graph_scale_dynamics.research import babe_late as L  # noqa: E402
from graph_scale_dynamics.research import quiet_moves as Q  # noqa: E402
from graph_scale_dynamics.scaleflow import one_shot  # noqa: E402

LAWS = {law["id"]: law for law in (*laws.BUILT_IN, laws.CONTROL)}
RUNS = (("d4", 64, 1), ("d4", 64, 2), ("d3", 64, 1), ("d5", 64, 3), ("d4n", 256, 1), ("d4", 1024, 5), ("d3", 64, 1, "random"), ("d4", 64, 3, "random"), ("d4", 64, 5, "random"), ("d5", 64, 4, "random"))
PLAIN_FIRST = (*(("d4n", 64, seed, "random") for seed in range(4)), ("d4n", 256, 2, "random"), ("d6", 64, 1), ("d6", 64, 2, "random"), ("d4n", 4096, 38, "random"))  # the last begins with 7.73 links a node: left to GSD alone it hung at its eighth sweep
STOPPED = (("d4", 64, 1), ("d3", 64, 1), ("d6", 64, 1), ("d4n", 256, 1), ("d4n", 256, 2, "random"), ("d6", 64, 1, "random"), ("d4n", 4096, 38, "random"))
MOST = {("d3", 64): 2_048_000, ("d6", 64): 256_000, ("d4n", 256): 64_000_000, ("d4", 1024): 1_024_000, ("d4n", 4096): 1_024_000}  # sweeps; the others go on to the lowest energy, however long
SAME = ("sweeps", "energy", "changes", "end", "reached")


def link(a, b):
    return (a, b) if a < b else (b, a)


def degree_of(name: str, n: int, seed: int, start: str) -> float | None:
    return laws.start_degree(LAWS[name], n, seed) if start == "random" else None


def begins(name: str, n: int, seed: int, start: str) -> list:
    return [] if start == "empty" else one_shot.given_start_of_the_chunk(runner.policy_of(n, start, degree_of(name, n, seed, start))["given_start"], None, n, seed)["edges"]


def told(name: str, n: int, seed: int, start: str, path: Path | None, *, state=None, stop=None) -> tuple:
    law = laws.at_size(LAWS[name], n)
    return law, *runner.run({"law": law, "n": n, "seed": seed, "start": start, "degree": degree_of(name, n, seed, start), "sweeps": MOST.get((name, n), 0), **({} if path is None else {"film": str(path)})}, state=state, stop_file=stop)


def changes_of(calls: list) -> tuple[np.ndarray, np.ndarray, list]:
    """Of moves that were made twice, those made last."""
    whens, prices, who = [], [], []
    for last, when, price, what in calls:
        while whens and whens[-1] > last:
            whens.pop()
            prices.pop()
            who.pop()
        whens += list(when)
        prices += list(price)
        who += [tuple(int(one) for one in row) for row in what]
    return whens, prices, who


def replayed(name: str, n: int, seed: int, start: str, folder: Path) -> list[str]:
    calls, path = [], folder / f"{name}-{n}-{seed}-{start}.film"
    through, last = film.CAMERA.through, [0.0]
    counted = film.FLOOR.made

    def heard(at, whens):
        last[0] = float(at or 0)
        counted(at, whens)

    def noted(spec, edges, energy, whens, prices, who, reach):
        calls.append((last[0], np.asarray(whens).tolist(), np.asarray(prices).tolist(), list(who)))
        through(spec, edges, energy, whens, prices, who, reach)
    film.CAMERA.through, film.FLOOR.made = noted, heard
    try:
        law, result, edges = told(name, n, seed, start, path)
    finally:
        film.CAMERA.through, film.FLOOR.made = through, counted
    spec, wrong = laws.spec(law), []
    whens, _prices, who = changes_of(calls)
    frames, held, links, at, frame_wrong = film.split(film.read_raw(path))[1], set(), {link(a, b) for a, b in begins(name, n, seed, start)}, 0, 0
    lowest = None if result["floor_a_node"] is None else n * laws.floor(law)
    energy, early, began = float(E.configuration_energy(spec, n, sorted(links))), 0, 2 * len(links) / n
    if start == "random" and abs(began - degree_of(name, n, seed, start)) > 1 / n + 1e-9:
        wrong.append(f"it began with {began:g} links a node, not the {degree_of(name, n, seed, start):g} its seed drew")
    prices = _prices
    for place, (sweeps, frame) in enumerate(frames):
        came, went = film.links_of(frame)
        held.difference_update(went)
        held.update(came)
        move = round(sweeps * n)
        while at < len(whens) and whens[at] <= move:
            change(links, who[at])
            energy += prices[at]
            at += 1
            early += lowest is not None and at < len(whens) and energy <= lowest + 1e-6 * max(1.0, abs(lowest))
        said = film.FRAME.unpack_from(frame)[1] * n
        frame_wrong += held != links or abs(said - E.configuration_energy(spec, n, sorted(links))) > 1e-3
    for row in who[at:]:
        change(links, row)
    print(f"1. {name}, N = {n}, seed {seed}, from {f"random, {began:.2f} links a node" if start == "random" else "empty"}: {result['end']}, {len(whens):,} changes in {result['sweeps']:,} sweeps, {len(frames)} frames, {result['cpu_run']:.1f} s of engines ({', '.join(one for one in result['by_engine'] if 'phase' not in one)})", flush=True)
    if links != {link(a, b) for a, b in edges}:
        wrong.append("the changes do not lead to the graph the run ended in")
    if len(whens) != result["changes"]:
        wrong.append(f"{result['changes']:,} changes counted, {len(whens):,} made")
    if frame_wrong:
        wrong.append(f"{frame_wrong} frames are not the graph at their move")
    if early:
        wrong.append("the lowest energy was reached before the end")
    if result["reached"] and round(whens[-1] / n) != result["sweeps"]:
        wrong.append("the run did not end on the move that reached the lowest energy")
    return wrong


def filmed(name: str, n: int, seed: int, start: str, folder: Path) -> list[str]:
    path, degree = folder / f"{name}-{n}-{seed}-{start}-plain.film", degree_of(name, n, seed, start)
    law, result, edges = told(name, n, seed, start, path)
    spec, held, bad, far, wrong = laws.spec(law), set(), 0, None, []
    first, frames = {link(a, b) for a, b in begins(name, n, seed, start)}, film.split(film.read_raw(path))[1]
    for sweeps, frame in frames:
        came, went = film.links_of(frame)
        held.difference_update(went)
        held.update(came)
        far = len(held ^ first) / max(1, round(sweeps * n)) if far is None else far
        bad += abs(film.FRAME.unpack_from(frame)[1] * n - E.configuration_energy(spec, n, sorted(held))) > 1e-3
    print(f"1. {name}, N = {n}, seed {seed}, from {start if degree is None else f'random, {2 * len(first) / n:.2f} links a node'}: {result['end']}, {len(frames)} frames", flush=True)
    if degree is not None and abs(2 * len(first) / n - degree) > 1 / n + 1e-9:
        wrong.append(f"it began with {2 * len(first) / n:g} links a node, not the {degree:g} its seed drew")
    if far > 4:
        wrong.append("the film does not begin with the graph the run began with")
    if bad:
        wrong.append(f"{bad} frames tell another energy than their graph has")
    if held != {link(a, b) for a, b in edges}:
        wrong.append("the last frame is not the graph the run ended in")
    return wrong


def change(links: set, who) -> None:
    kind, a, b, c, d = who
    kind = Q.KINDS[kind]
    if kind == "swapped":
        links.difference_update((link(a, b), link(c, d)))
        links.update((link(a, c), link(b, d)))
    elif kind.startswith("added"):
        links.add(link(a, b))
    else:
        links.discard(link(a, b))


def stopped_and_gone_on(name: str, n: int, seed: int, start: str, folder: Path) -> list[str]:
    _law, whole, edges = told(name, n, seed, start, folder / "whole.film")
    _law, bare, bare_edges = told(name, n, seed, start, None)
    state, stops, path, stop, waits = None, 0, folder / "cut.film", folder / "cut.stop", 0.08
    while True:
        watch = threading.Timer(waits, stop.touch)
        watch.start()
        try:
            _law, cut, cut_edges = told(name, n, seed, start, path, state=state, stop=stop)
            break
        except runner.Stopped as stopped:
            state, stops = stopped.state, stops + 1
            waits = min(waits * 1.15, 3.0)
        finally:
            watch.cancel()
            stop.unlink(missing_ok=True)
    ends = [film.graph_after(film.split(film.read_raw(one))[1]) for one in (folder / "whole.film", path)]
    print(f"2. {name}, N = {n}, seed {seed}, from {start}: stopped {stops} times", flush=True)
    found = [f"{what}: {key} is {other[key]}, not {whole[key]}" for what, other in (("stopped and gone on", cut), ("not filmed", bare)) for key in SAME if other[key] != whole[key]]
    if {link(a, b) for a, b in cut_edges} != {link(a, b) for a, b in edges} or {link(a, b) for a, b in bare_edges} != {link(a, b) for a, b in edges}:
        found.append("another graph at the end")
    if ends[0] != ends[1]:
        found.append("another last frame")
    for one in (folder / "whole.film", path):
        one.unlink()
    return found


def by_name(moves) -> dict:
    out: dict = {}
    for name, chance in moves:
        out[name] = out.get(name, 0.0) + chance
    return out


def chances(name: str, n: int) -> list[str]:
    law, wrong, count, worst, late = laws.at_size(LAWS[name], n), 0, 0, 0.0, 0
    spec = laws.spec(law)
    if not L.covers(spec, n):
        print(f"3. {name}, N = {n}: not a law or a processor for the sampler")
        return []
    edges, last = np.zeros((0, 2), dtype=np.int32), 0.0
    for sweeps in (3, 1_000, 1_000_000, 30_000_000):
        made = L.run(spec, n, edges, 5, moves_to=float(sweeps * n), last=last)
        edges, last = made["edges"], float(sweeps * n)
        links = [link(a, b) for a, b in edges.tolist()]
        full = set(np.flatnonzero(np.bincount(edges.reshape(-1), minlength=n) >= L.FULLEST).tolist())  # the sampler holds no ninth link at a node: a run hands over to another engine there
        one = by_name((("toggle", link(*m["toggle"])) if "toggle" in m else ("swap", *sorted(link(*p) for p in m["on"]), *sorted(link(*p) for p in m["off"])), m["chance"]) for m in Q.moves(spec, n, links) if "toggle" not in m or link(*m["toggle"]) in set(links) or not full & set(m["toggle"]))
        found = L.told(spec, n, links)
        two = by_name((("swap", *sorted((link(k[1], k[3]), link(k[2], k[4]))), *sorted((link(k[1], k[2]), link(k[3], k[4])))) if k[0] == "swapped" else ("toggle", link(k[1], k[2])), chance) for k, (_price, chance) in found["moves"].items())
        late, count = late + bool(found["late"]), count + len(one)
        wrong += sum(chance > 1e-12 for name, chance in one.items() if name not in two) + sum(chance > 1e-12 for name, chance in two.items() if name not in one)
        worst = max([worst, *(abs(two[name] / chance - 1) for name, chance in one.items() if name in two)])
    print(f"3. {name}, N = {n}: {count:,} moves of 4 graphs ({late} of them settled), {wrong} in one engine only, largest difference in chance {worst:.1e} of it", flush=True)
    return ["the sampler's chances are not the quiet engine's"] if wrong or worst > 1e-9 else []


def main() -> None:
    began, wrong = time.monotonic(), []
    with tempfile.TemporaryDirectory(prefix="gsd2-check-") as held:
        folder = Path(held)
        for one in RUNS:
            wrong += [f"{one}: {what}" for what in replayed(*one[:3], *(one[3:] or ("empty",)), folder)]
        for one in PLAIN_FIRST:
            wrong += [f"{one}: {what}" for what in filmed(*one[:3], *(one[3:] or ("empty",)), folder)]
        for one in STOPPED:
            wrong += [f"{one}: {what}" for what in stopped_and_gone_on(*one[:3], *(one[3:] or ("empty",)), folder)]
    for one in (("d4", 64), ("d4n", 256), ("d3", 64), ("d5", 64), ("d4", 25)):
        wrong += [f"{one}: {what}" for what in chances(*one)]
    print("as it should be" if not wrong else "NOT AS IT SHOULD BE:\n  " + "\n  ".join(wrong), f"({time.monotonic() - began:.0f} s)")
    raise SystemExit(bool(wrong))


if __name__ == "__main__":
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    main()
