"""Is what the Optimizations page rests on right?  uv run python tools/check_draws.py
1. The draws engine (gsd/.../babe_draws.py) below beta 3.75, where GSD does not use it: every move a graph can make, and its chance, against GSD's quiet engine.
2. The energy a trial keeps count of, and the lab's own reckoning of an energy, against GSD's configuration_energy.
3. A perfect sheet, found by a trial, against GSD's sheet reader and the lowest energy of the law."""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np  # noqa: E402

from lab import laws, leaning, trial  # noqa: E402
from graph_scale_dynamics.engine import engine as E  # noqa: E402
from graph_scale_dynamics.research import babe_draws as D  # noqa: E402
from graph_scale_dynamics.research import babe_moves as B  # noqa: E402
from graph_scale_dynamics.research import quiet_moves as Q  # noqa: E402

LAW, N = laws.BUILT_IN[1], 64


def link(a, b):
    return (a, b) if a < b else (b, a)


def by_name(moves):
    out = {}
    for name, chance in moves:
        out[name] = out.get(name, 0.0) + chance
    return out


def draws_told(spec, edges):
    covers = B.covers  # GSD's own bound on beta, lifted for this comparison only
    B.covers = lambda given, n: covers({**given, "dynamics": {**given["dynamics"], "beta": 4.0}}, n)
    try:
        return D.told(spec, N, edges)["moves"]
    finally:
        B.covers = covers


def main() -> None:
    wrong = moves = 0
    worst = gap = 0.0
    for beta in (4.0, 3.0, 2.0, 1.0):
        law = {**LAW, "beta": beta}
        spec = laws.spec(law)
        for start in trial.STARTS:
            engine, edges, last = trial.Engine(law, N), np.array(sorted(link(a, b) for a, b in trial.links_of_the_start(start, N, 5)), dtype=np.int32).reshape(-1, 2), 0.0
            energy = E.configuration_energy(spec, N, edges.tolist())
            for sweeps in (30, 300, 3000, 30000):
                while last < sweeps * N:
                    (_when, prices, _who), edges, at, done = engine.go(beta, edges, 11, last=last, to=float(sweeps * N))
                    energy, last = energy + float(np.sum(prices)), float(sweeps * N) if done else at
                links = [link(a, b) for a, b in edges.tolist()]
                truth = E.configuration_energy(spec, N, links)
                gap = max(gap, abs(truth - energy), abs(truth - leaning.energy_of(law, N, links)))
                one = by_name((("toggle", link(*m["toggle"])) if "toggle" in m else ("swap", *sorted(link(*p) for p in m["on"]), *sorted(link(*p) for p in m["off"])), m["chance"]) for m in Q.moves(spec, N, links))
                two = by_name((("swap", *sorted((link(k[1], k[3]), link(k[2], k[4]))), *sorted((link(k[1], k[2]), link(k[3], k[4])))) if k[0] == "swapped" else ("toggle", link(k[1], k[2])), chance) for k, (_price, chance) in draws_told(spec, links).items())
                moves += len(one)
                wrong += sum(chance > 1e-12 for name, chance in one.items() if name not in two) + sum(chance > 1e-12 for name, chance in two.items() if name not in one)
                worst = max([worst, *(abs(two[name] / chance - 1) for name, chance in one.items() if name in two)])
    print(f"1. {moves:,} moves: {wrong} in one engine only, largest difference in chance {worst:.1e} of it")
    print(f"2. largest gap between the energies {gap:.1e}")
    for start in trial.STARTS:
        seeds = [random.Random(start).randrange(10 ** 6) for _ in range(6)]
        found = [trial.trial(LAW, N, start, seed, sweeps=1e8, work=5e7) for seed in seeds]
        print(f"3. from {start}: {sum('hit' in one for one in found)} of {len(found)} trials found a sheet:", ", ".join(one["hit"]["shape"] for one in found if "hit" in one))
        wrong += any(abs(one["above"]) > 1e-9 for one in found if one.get("shape"))
    print("as it should be" if not wrong and worst < 1e-9 and gap < 1e-6 else "NOT AS IT SHOULD BE")
    raise SystemExit(0 if not wrong and worst < 1e-9 and gap < 1e-6 else 1)


if __name__ == "__main__":
    main()
