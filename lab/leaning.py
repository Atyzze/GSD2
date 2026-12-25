"""What a graph that is still on its way looks like so far. The lab's own reading: GSD names a sheet only once it is closed and perfect.

Only the part that is right counts: squares whose four nodes have the right links and squares around them. They are glued along every link
that lies in exactly two of them, which gives patches of surface with holes where the graph is not right yet. Each hole is thought closed by a
disc, and the Euler number and the side of the largest patch say what it is so far. As long as a hole is left the shape is called torn.

This is how a graph looks now, not what it will become. Of 1,000 seeds at degree 4 and N=64, 80% ended as a torus; of the moments at which a
graph had one of the usual looks, 78% to 86% led to a torus, whichever look it was. The last holes can still turn one shape into the other.
"""
from __future__ import annotations

from . import laws
from .cubes import _near, cubes_of, squares_of
from graph_scale_dynamics.engine import engine as E

OPEN = "no shape yet"
ENOUGH = 0.5  # of a piece's nodes must be right before a shape is named


class _Joined:
    def __init__(self, count: int):
        self.up = list(range(count))

    def top(self, x: int) -> int:
        up = self.up
        while up[x] != x:
            up[x] = up[up[x]]
            x = up[x]
        return x

    def join(self, a: int, b: int) -> bool:
        a, b = self.top(a), self.top(b)
        if a == b:
            return False
        self.up[a] = b
        return True


def energy_of(law: dict, n: int, edges, squares=None, adj=None) -> float:
    """As GSD reckons it: only squares without a diagonal are rewarded, but on the overlap of a link every square counts, also one with a diagonal. (Checked against GSD's own configuration_energy by tools/check_draws.py.)"""
    if "anchor" not in law:  # a law with other terms: GSD's own count of them
        return float(E.configuration_energy(laws.spec(law), n, sorted((min(a, b), max(a, b)) for a, b in edges)))
    adj = adj or _near(n, edges)
    count = len(squares_of(adj)) if squares is None else len(squares)
    pairs = 0
    for a, near in enumerate(adj):
        for b in near:
            if a < b:
                on = sum(len(near & adj[d]) - 1 for d in adj[b] if d != a)  # ways a-c-d-b, but for c = b
                pairs += on * (on - 1) // 2
    return float(law["anchor"]) * sum((len(near) - int(law["k"])) ** 2 for near in adj) - float(law["square"]) * count + float(law["overlap"]) * pairs


def pieces_of(n: int, edges) -> list[int]:
    """For every node the number of its piece."""
    held = _Joined(n)
    for u, v in edges:
        held.join(u, v)
    names: dict = {}
    return [names.setdefault(held.top(node), len(names)) for node in range(n)]


def figures(n: int, k: int, adj, squares) -> list[str]:
    """Around every node: 'ring' where its links and squares close in one ring (a point of a surface), 'pinched' where they close in more than one, '' where the node is not right yet."""
    around: list[list] = [[] for _ in range(n)]
    for a, b, c, d in squares:
        around[a].append((d, b))
        around[b].append((a, c))
        around[c].append((b, d))
        around[d].append((c, a))
    out = []
    for node in range(n):
        pairs = around[node]
        if len(adj[node]) != k or len(pairs) != k:
            out.append("")
            continue
        beside: dict = {}
        for a, b in pairs:
            beside.setdefault(a, []).append(b)
            beside.setdefault(b, []).append(a)
        if len(beside) != k or any(len(two) != 2 for two in beside.values()):
            out.append("")
            continue
        begin = before = pairs[0][0]
        here, steps = beside[begin][0], 1
        while here != begin and steps <= k:
            one, two = beside[here]
            before, here = here, two if one == before else one
            steps += 1
            if one == two and here == before:
                break
        out.append("ring" if steps == k else "pinched")
    return out


def patches(squares) -> list[dict]:
    """The surfaces the squares make: squares, Euler number, holes, and whether left stays left."""
    f = len(squares)
    sides: dict = {}
    for at, square in enumerate(squares):
        for place in range(4):
            a, b = square[place], square[(place + 1) % 4]
            sides.setdefault((a, b) if a < b else (b, a), []).append((at, place, a < b))
    corners, whole = _Joined(4 * f), _Joined(f)
    turned: list[list] = [[] for _ in range(f)]
    glued = [False] * (4 * f)
    links = [0] * f
    for held in sides.values():
        if len(held) != 2 or held[0][0] == held[1][0]:
            continue
        (one, p, up), (two, q, high) = held
        glued[4 * one + p] = glued[4 * two + q] = True
        whole.join(one, two)
        links[one] += 1
        first, second = (4 * one + p, 4 * one + (p + 1) % 4), (4 * two + q, 4 * two + (q + 1) % 4)
        same = up == high  # both run through the link the same way, so one of them has to be turned over
        corners.join(first[0], second[0] if same else second[1])
        corners.join(first[1], second[1] if same else second[0])
        turned[one].append((two, same))
        turned[two].append((one, same))
    rim = _Joined(4 * f)
    for side in range(4 * f):
        if not glued[side]:
            a, b = corners.top(side), corners.top(4 * (side // 4) + (side + 1) % 4)
            rim.join(a, b)
    out: dict = {}
    for at in range(f):
        out.setdefault(whole.top(at), []).append(at)
    found = []
    for members in out.values():
        points = {corners.top(4 * at + place) for at in members for place in range(4)}
        open_sides = [4 * at + place for at in members for place in range(4) if not glued[4 * at + place]]
        holes = len({rim.top(corners.top(side)) for side in open_sides})
        lines = 4 * len(members) - sum(links[at] for at in members)
        way, kept, todo = {members[0]: False}, True, [members[0]]
        while todo and kept:
            here = todo.pop()
            for other, same in turned[here]:
                want = way[here] != same
                if other not in way:
                    way[other] = want
                    todo.append(other)
                elif way[other] != want:
                    kept = False
                    break
        found.append({"squares": members, "euler": len(points) - lines + len(members), "holes": holes, "left_stays_left": kept})
    return sorted(found, key=lambda one: -len(one["squares"]))


def read(n: int, edges, law: dict) -> dict:
    """{"looks": a short name, "share": the nodes that are right, "pieces", "energy", "words"}"""
    k, adj = law["k"], _near(n, edges)
    squares = list(squares_of(adj).values())
    energy = energy_of(law, n, edges, squares, adj)
    of = pieces_of(n, edges)
    count = max(of) + 1 if of else 0
    size = [0] * count
    for piece in of:
        size[piece] += 1
    said = {"energy": energy, "pieces": count}
    if k is None:
        return {**said, "looks": OPEN, "share": 0.0, "words": "no term of this law asks for a number of links at a node, so no node is told to be right"}
    if k == 6:
        cubes = len(cubes_of(adj, squares_of(adj)))
        return {**said, "looks": OPEN, "share": round(min(1.0, cubes / n), 4), "words": f"{cubes} cubes, of {n} in a 3D grid"}
    figure = figures(n, k, adj, squares)
    right = [0] * count
    for node, name in enumerate(figure):
        right[of[node]] += bool(name)
    share = sum(right) / n
    if k == 3:
        cubes = sum(right[piece] == 8 == size[piece] for piece in range(count))
        return {**said, "looks": "cubes" if cubes == count else "ladders and cubes" if cubes else "ladders" if share or _ladder(adj, squares) else OPEN, "share": round(share, 4), "words": f"{cubes} of {n // 8} cubes"}
    found: dict[int, list] = {}
    core = [square for square in squares if all(figure[node] for node in square)]
    for patch in patches(core):
        found.setdefault(of[core[patch["squares"][0]][0]], []).append(patch)
    names, words = [], []
    for piece in sorted(range(count), key=lambda one: -size[one]):
        patch = (found.get(piece) or [None])[0]
        if size[piece] < 3 * k or patch is None or right[piece] < ENOUGH * size[piece]:
            names.append(None)
            continue
        closed = patch["euler"] + patch["holes"]
        pinched = sum(name == "pinched" for node, name in enumerate(figure) if of[node] == piece)
        two, whole = patch["left_stays_left"], right[piece] == size[piece]
        side, torn = "two-sided" if two else "one-sided", "" if whole else "torn "
        if pinched > 0.1 * right[piece]:
            names.append(torn + "pinched sheet")
            pillows = sum(len(one["squares"]) == 3 and one["euler"] == 2 and not one["holes"] for one in found[piece])
            rest = [surface(one["euler"] + one["holes"], one["left_stays_left"]) for one in found[piece] if len(one["squares"]) > 3]
            words.append(f"{pillows} pillows of 3 squares pinned to " + (" and ".join(rest) if len(rest) < 3 else f"{len(rest)} larger patches" if rest else "each other"))
            continue
        elif two and closed == 2:
            names.append("sheet or tube")
        elif k == 4:
            names.append(torn + ("torus" if two else "Klein bottle") if closed == 0 else f"{side} tangle")
        else:
            names.append(f"{torn}{side} surface")
        holes = patch["holes"]
        words.append(f"{size[piece]} nodes; the part that is right is {side}" + ("" if whole and not holes else f", with {holes} hole{'s' if holes != 1 else ''}") + f", and has Euler number {closed}".replace("-", "\u2212") + (" once they are closed" if holes > 1 else " once it is closed" if holes else ""))
    return {**said, "looks": joined(names), "share": round(share, 4), "words": "; ".join(words[:4])}


def _ladder(adj, squares) -> bool:
    return len(squares) >= len(adj) / 4 and sum(len(near) == 3 for near in adj) > 0.7 * len(adj)


def surface(euler: int, two_sided: bool) -> str:
    """A closed surface in words."""
    named = {(2, True): "a sphere", (1, False): "a projective plane", (0, True): "a torus", (0, False): "a Klein bottle"}
    return named.get((euler, two_sided)) or f"a {'two' if two_sided else 'one'}-sided surface of Euler number \u2212{-euler}"


MANY = {"torus": "tori", "sheet or tube": "sheets or tubes"}


def several(name: str) -> str:
    return next((name[:-len(one)] + many for one, many in MANY.items() if name.endswith(one)), name + "s")


def joined(names: list) -> str:
    if not names or names[0] is None or any(name is None for name in names):
        return OPEN
    counts: dict = {}
    for name in names:
        counts[name] = counts.get(name, 0) + 1
    return " + ".join((name if count == 1 else f"{count} {several(name)}") for name, count in sorted(counts.items(), key=lambda one: one[0]))
