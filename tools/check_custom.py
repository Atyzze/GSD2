"""Are the laws of the Custom Hamiltonian tab GSD's own, and is a run given the temperature of its size?

    uv run python tools/check_custom.py

The names below were made by GSD's own law language (graph_scale_dynamics/dsl/dsl.py, pull request 220), so a law kept here has the name it has there.
"""
import copy
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lab import laws, leaning, runner  # noqa: E402
from graph_scale_dynamics.engine import engine as E  # noqa: E402

BABE = laws.spec(next(law for law in laws.BUILT_IN if law.get("control")))
NAMES = [  # beta at 256 nodes, how it follows N, the first letters of the name, and beta at 64, 256, 1,024 and 4,096 nodes
    (4.0, None, "a283415b10db", (4.0, 4.0, 4.0, 4.0)),
    (4.0, {"scale": "power", "p": 0}, "a283415b10db", (4.0, 4.0, 4.0, 4.0)),
    (4.06525, {"scale": "plus_log_N", "r": 0.5934}, "2ded0f00e143", (3.24262292611, 4.06525, 4.88787707389, 5.71050414778)),
    (4.06525, {"scale": "power", "p": 0.14}, "d445fcc73954", (3.34810338295, 4.06525, 4.93600575379, 5.99327293559)),
    (4.06525, {"scale": "log_N"}, "961ce1be1d35", (3.0489375, 4.06525, 5.0815625, 6.097875)),
    (4.06525, {"scale": "inv_log_N"}, "50fd9739cf3c", (5.42033333333, 4.06525, 3.2522, 2.71016666667)),
    (4.06525, {"scale": "inv_N"}, "c62dc78328a5", (16.261, 4.06525, 1.0163125, 0.254078125)),
    (4.06525, {"scale": "inv_sqrt_N"}, "6bda17efd7e5", (8.1305, 4.06525, 2.032625, 1.0163125)),
]
bad = 0


def check(said: str, fine: bool) -> None:
    global bad
    bad += not fine
    print(f"{'ok   ' if fine else 'WRONG'} {said}")


def coupled(beta: float, way: dict | None) -> dict:
    given = copy.deepcopy(BABE)
    given["dynamics"].update(beta=beta, **({"beta_scale": way} if way else {}))
    return laws.custom(given)


for beta, way, name, betas in NAMES:
    law = coupled(beta, way)
    check(f"{way or 'the same at every N'}: {laws.whole_name(law)[:12]}", laws.whole_name(law).startswith(name) and tuple(laws.at_size(law, n)["beta"] for n in laws.RUNGS) == betas)

for way in ("log_N", {"scale": "square"}, {"scale": "power"}, {"scale": "power", "p": 3}, {"scale": "plus_log_N", "r": 3}, {"scale": "plus_log_N", "r": -0.5}, {"scale": "log_N", "p": 1}):
    try:
        coupled(4.0, way)
        check(f"{way} is refused", False)
    except ValueError as wrong:
        check(f"{way} is refused: {wrong}", True)


def ends(law: dict, n: int, runs_as: str) -> list:
    simulate, policy = runner.simulate_with("auto", runner.policy_of(n, "empty"), runs_as)
    [chain] = simulate(laws.spec(law), n, 5, record_points=5, target_sweeps=4000, mean_degree_cap=policy["mean_degree_cap"], only="empty")["sampling_checkpoint"]["chains"]
    return sorted(map(tuple, chain["edge_list"]))


law = coupled(4.06525, {"scale": "plus_log_N", "r": 0.5934})
for n in (64, 256):
    there = laws.at_size(law, n)
    plain = coupled(there["beta"], None)
    made = ends(there, n, there["runs_as"])
    check(f"a run of {n} nodes is the run at beta {there['beta']:.4g}", made == ends(plain, n, there["runs_as"]) and (n == 256 or made != ends(coupled(4.06525, None), n, there["runs_as"])))

drawn = random.Random(7)
for law in (*laws.BUILT_IN, laws.custom({**BABE, "terms": [*BABE["terms"], {"op": "triangle_count", "params": {}, "coeff": {"c0": -1.5, "scale": "power", "p": -0.3}}]})):
    edges = sorted({tuple(sorted(drawn.sample(range(40), 2))) for _ in range(90)})
    check(f"{law.get('name') or laws.formula(law)}: the energy a film shows is GSD's", abs(leaning.read(40, edges, law)["energy"] - E.configuration_energy(laws.spec(law), 40, edges)) < 1e-9)
raise SystemExit(bool(bad))
