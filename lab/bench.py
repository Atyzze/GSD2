"""The engine race. Every engine goes on from the very same graph, and all are measured in one unit: tries passed a second of the processor.

An engine that makes every try passes them one by one. One that makes no refused move skips over them: its speed is how many tries lie between two
changes on this graph, over what one change costs it, so the two kinds stand on one axis. GSD's own check is made too: the engines of a kind must end on the same graph, to the last link.
"""
from __future__ import annotations

import json
import sys
import time

from . import laws, runner
from graph_scale_dynamics.research import quiet_moves
from graph_scale_dynamics.services.worker import drawn_at_every_size, engine_registry as R

AGES = (1000, 64000)
SETTLED, SETTLED_TO = 4096000, 1024  # a third graph, long settled: for laws the fastest engines cover, which alone get there soon, to so many nodes
SECONDS = 1.0
FEW, MOST = 24, 1000
QUIET_TO = {"quiet_moves": 1024}
OWN_NUMBERS = "sampler"  # its random numbers are its own, so its graph is its own too
SLOW = {"python": 60_000}


def aged(law: dict, n: int, seed: int, sweeps: int) -> list[tuple[int, int]]:
    """The graph of a law's own run from empty after so many sweeps, on the fastest engines."""
    simulate, policy = runner.simulate_with("auto", runner.policy_of(n, "empty"))
    found = simulate(laws.spec(law), n, seed, record_points=2, target_sweeps=sweeps, mean_degree_cap=policy["mean_degree_cap"], only="empty")
    [chain] = found["sampling_checkpoint"]["chains"]
    return [(int(u), int(v)) for u, v in chain["edge_list"]]


def every_try(name: str, law: dict, n: int, seed: int, edges, tries: int) -> dict:
    spec, simulate = laws.spec(law), R.simulate_of(name)
    given = {"name": "aged", "family": "aged", "edges": list(edges)}
    sweeps = max(1, tries // n)
    began = time.process_time()
    found = simulate(spec, n, seed, record_points=2, target_sweeps=sweeps, given_start=given, only="given")
    spent = time.process_time() - began
    [chain] = found["sampling_checkpoint"]["chains"]
    return {"tries": sweeps * n, "seconds": spent, "changes": sum(int(value) for value in chain["accepted"].values()), "graph": hash(tuple(sorted(tuple(sorted(pair)) for pair in chain["edge_list"])))}


def no_refused(module, law: dict, n: int, seed: int, edges, most: int, seconds: float = 0.0) -> dict:
    """The next `most` changes from this graph, made over and over until `seconds` have gone: what one change costs, the graph's own set-up counted in."""
    spec, spent, rounds = laws.spec(law), 0.0, 0
    while True:
        began = time.process_time()
        found = module.run(spec, n, edges, seed, moves_to=1e300, most=most, seconds=60.0)
        spent, rounds = spent + time.process_time() - began, rounds + 1
        if spent >= seconds or rounds >= 400:
            break
    graph = found["edges"].tolist() if hasattr(found["edges"], "tolist") else found["edges"]
    return {"tries": float(found["last"]), "changes": int(found["events"]), "seconds": spent / rounds, "graph": hash(tuple(sorted(tuple(sorted(pair)) for pair in graph))), "ended": found["ended"]}


def race(asked: list[dict], sizes, tell, *, seed: int = 7, ages=AGES) -> None:
    for given in asked:
        for n in sizes:
            law = laws.at_size(given, n)
            spec = laws.spec(law)
            for age in (*ages, *((SETTLED,) if n <= SETTLED_TO and drawn_at_every_size.covers(spec, n) else ())):
                edges = aged(law, n, seed, age)
                base = {"law": law["id"], "n": n, "age": age}
                graphs: dict = {}
                quick = every_try(runner.best_base(), law, n, seed, edges, 200_000)
                tries = int(min(3e7, max(2e5, SECONDS * 0.6 * quick["tries"] / max(1e-3, quick["seconds"]))))
                for name in runner.PLAIN:
                    if not R.ENGINES[name].reference and not (R.cpu_runs(name) and R._rust_available(name)):
                        continue
                    own = min(tries, SLOW.get(name, tries))
                    made = every_try(name, law, n, seed, edges, own)
                    beside = graphs.get(made["tries"])
                    if beside is None:
                        if own != tries:
                            beside = every_try(runner.best_base(), law, n, seed, edges, own)["graph"]
                        else:
                            graphs[made["tries"]] = beside = made["graph"]
                    tell(dict(base, engine=name, kind="every try", tries=made["tries"], seconds=round(made["seconds"], 5), changes=made["changes"], a_second=made["tries"] / max(1e-9, made["seconds"]), same=made["graph"] == beside))
                known, stretch = None, None
                for name, module in runner.skipping().items():
                    if n > QUIET_TO.get(name, n) or not (module.covers(spec) if module is quiet_moves else module.covers(spec, n)):
                        continue
                    try:
                        module.run(spec, n, edges, seed, moves_to=1e300, most=1, seconds=5.0)
                        short = no_refused(module, law, n, seed, edges, FEW)
                        if name != OWN_NUMBERS:
                            known = known or short["graph"]
                            stretch = stretch or short["tries"] / max(1, short["changes"])
                        elif stretch is None:
                            stretch = short["tries"] / max(1, short["changes"])
                        most = FEW if short["seconds"] > SECONDS else max(FEW, min(MOST, int(4 * SECONDS * short["changes"] / max(1e-9, short["seconds"]))))
                        made = short if most == FEW else no_refused(module, law, n, seed, edges, most, SECONDS)
                    except (RuntimeError, ArithmeticError, ValueError, OSError) as failed:
                        tell(dict(base, engine=name, kind="no refused move", error=str(failed)[:200]))
                        continue
                    a_change = made["seconds"] / max(1, made["changes"])
                    tell(dict(base, engine=name, kind="no refused move", seconds=round(made["seconds"], 6), changes=made["changes"], a_change=1e6 * a_change, tries_a_change=stretch,
                              a_second=stretch / max(1e-12, a_change) if short["changes"] else None, same=None if name == OWN_NUMBERS else short["graph"] == known, ended=made["ended"]))
                    if hasattr(module, "let_go"):
                        module.let_go()


def child(asked: str, told) -> None:
    """In a process of its own: rows go back through the queue."""
    given = json.loads(asked)
    try:
        race(given["laws"], given["sizes"], lambda row: told.put(("row", row)))
        told.put(("end", None))
    except BaseException as failed:  # noqa: BLE001
        told.put(("end", f"{type(failed).__name__}: {failed}"[:400]))


if __name__ == "__main__":
    wanted = [law for law in laws.BUILT_IN if len(sys.argv) < 2 or law["id"] in sys.argv[1].split(",")]
    race(wanted, [int(n) for n in (sys.argv[2] if len(sys.argv) > 2 else "64,256,1024,4096").split(",")], lambda row: print(json.dumps(row), flush=True))
