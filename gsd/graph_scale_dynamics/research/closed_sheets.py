from __future__ import annotations

from collections import deque
from math import gcd

CONTRACT = "gsd-closed-sheets-2"
SQUARES, TRIANGLES = "squares", "triangles"
FLAT_DEGREE = {SQUARES: 4, TRIANGLES: 6}
NAMES = {(2, True): "sphere", (1, False): "projective plane", (0, True): "torus", (0, False): "Klein bottle"}
LONG_FROM = 4.0
LINKS_A_NODE_AT_MOST, PIECES_NAMED = 6, 8
A_PRIME = 2 ** 31 - 1
STEPS, STILL = ((1, 0), (0, 1), (-1, 0), (0, -1)), (1, 0, 0, 1)
SAID = ("a graph is a closed sheet of squares (or of triangles) where every link lies in exactly two of them and the faces round every node close into one ring: it then has two dimensions at every node, with no edge and no branch, "
        "whatever its size. Its nodes less its links plus its faces, and whether left stays left all the way round, say which closed sheet it is. A flat one, four links a node (six for triangles), is unrolled onto the plane: "
        "the shortest way round it, in steps, is its width, and its nodes over that its length; one pass over the graph tells it, from the steps by which the plane comes back onto itself. It refuses one so narrow that a way round it is itself a square. Its Betti numbers count its pieces, its ways round that no faces fill, and the closed rooms its faces shut in: 1, 2, 1 for a torus, 1, 1, 0 for a Klein bottle, "
        "1, 0, 1 for a sphere (over the fractions, by a count modulo a prime of 31 bits). Of a graph that is no closed sheet `ending` says how far it is from one: the links that do not lie in exactly two faces, the nodes whose faces do not close into one ring, "
        "and the Betti numbers of the faces it has")


def _near(n: int, edges) -> list[set[int]]:
    adj: list[set[int]] = [set() for _ in range(int(n))]
    for u, v in edges:
        adj[int(u)].add(int(v))
        adj[int(v)].add(int(u))
    return adj


def _on_the_link(adj: list[set[int]], kind: str, u: int, v: int) -> list[tuple[int, ...]]:
    near = adj[u]
    return [(u, v, w) for w in near & adj[v]] if kind == TRIANGLES else [(u, v, w, x) for w in adj[v] - {u} if w not in near for x in (adj[w] & near) - {v} if x not in adj[v]]


def _turned(face: tuple[int, ...]) -> tuple[int, ...]:
    at = face.index(min(face))
    turned = face[at:] + face[:at]
    return turned if turned[1] < turned[-1] else (turned[0], *turned[:0:-1])


def _faces(adj: list[set[int]], kind: str) -> list[tuple[int, ...]] | None:
    found = set()
    for u, near in enumerate(adj):
        for v in near:
            if u >= v:
                continue
            on = _on_the_link(adj, kind, u, v)
            if len(on) != 2:
                return None
            found.update(map(_turned, on))
    return sorted(found)


def _beside(n: int, faces) -> list[dict[int, list[int]]]:
    beside: list[dict[int, list[int]]] = [{} for _ in range(n)]
    for face in faces:
        for at, node in enumerate(face):
            before, after = face[at - 1], face[(at + 1) % len(face)]
            beside[node].setdefault(before, []).append(after)
            beside[node].setdefault(after, []).append(before)
    return beside


def _rings(n: int, adj: list[set[int]], faces: list[tuple[int, ...]]) -> list[dict[int, list[int]]] | None:
    beside = _beside(n, faces)
    return beside if all(_one_ring(ring, adj[node]) for node, ring in enumerate(beside)) else None


def _one_ring(ring: dict[int, list[int]], near: set[int]) -> bool:
    if not ring or set(ring) != near or any(len(pair) != 2 for pair in ring.values()):
        return False
    begin = next(iter(ring))
    before, at, passed = begin, ring[begin][0], 1
    while at != begin:
        before, at, passed = at, ring[at][0] if ring[at][0] != before else ring[at][1], passed + 1
        if passed > len(ring):
            return False
    return passed == len(ring)


def _left_stays_left(faces: list[tuple[int, ...]]) -> bool:
    on: dict[tuple[int, int], list[tuple[int, bool]]] = {}
    for at, face in enumerate(faces):
        for u, v in zip(face, (*face[1:], face[0]), strict=True):
            on.setdefault((min(u, v), max(u, v)), []).append((at, u < v))
    beside: list[list[tuple[int, bool]]] = [[] for _ in faces]
    for (one, way), (other, its_way) in on.values():
        beside[one].append((other, way == its_way))
        beside[other].append((one, way == its_way))
    turned = {0: False}
    waiting = deque([0])
    while waiting:
        at = waiting.popleft()
        for other, unlike in beside[at]:
            wanted = turned[at] ^ unlike
            if other not in turned:
                turned[other] = wanted
                waiting.append(other)
            elif turned[other] != wanted:
                return False
    return True


def _whole(adj: list[set[int]]) -> bool:
    return len(_parts(adj)[0]) == len(adj)


def _parts(adj: list[set[int]]) -> list[list[int]]:
    seen: set[int] = set()
    out = []
    for begin in range(len(adj)):
        if begin in seen:
            continue
        piece = [begin]
        seen.add(begin)
        for node in piece:
            new = sorted(adj[node] - seen)
            seen.update(new)
            piece += new
        out.append(piece)
    return out


def betti(adj: list[set[int]], faces: list[tuple[int, ...]]) -> list[int]:
    parts = _parts(adj)
    place = {node: at for at, node in enumerate(node for part in parts for node in part)}
    links = sum(len(near) for near in adj) // 2
    kept: dict[tuple[int, int], dict[tuple[int, int], int]] = {}
    for face in sorted(tuple(place[node] for node in face) for face in faces):
        border: dict[tuple[int, int], int] = {}
        for u, v in zip(face, (*face[1:], face[0]), strict=True):
            border[(max(u, v), min(u, v))] = 1 if u < v else A_PRIME - 1
        while border and (last := max(border)) in kept:
            times = A_PRIME - border[last]
            for link, value in kept[last].items():
                new = (border.get(link, 0) + times * value) % A_PRIME
                if new:
                    border[link] = new
                else:
                    border.pop(link, None)
        if border:
            whole = pow(border[max(border)], A_PRIME - 2, A_PRIME)
            kept[max(border)] = {link: value * whole % A_PRIME for link, value in border.items()}
    return [len(parts), links - (len(adj) - len(parts)) - len(kept), len(faces) - len(kept)]


def _unrolled(adj: list[set[int]], beside: list[dict[int, list[int]]]) -> set[tuple[int, ...]]:
    ring: list[list[int] | None] = [None] * len(adj)

    def round_(node: int) -> list[int]:
        if ring[node] is None:
            right = min(adj[node])
            up, down = beside[node][right]
            ring[node] = [right, up, next(iter(adj[node] - {right, up, down})), down]
        return ring[node]

    def ahead(node: int, slot: int, turn: int) -> tuple[int, int, int]:
        here = round_(node)
        to, side = here[slot % 4], here[(slot + turn) % 4]
        there, corner = round_(to), next(other for other in beside[to][node] if other in adj[side])
        slot = (there.index(node) + 2) % 4
        return to, slot, 1 if (there.index(corner) - slot) % 4 == 1 else -1

    stands: list[tuple[int, int, int, int] | None] = [None] * len(adj)
    stands[0] = (0, 0, 0, 1)
    waiting, back = deque([0]), set()
    while waiting:
        node = waiting.popleft()
        x, y, slot, turn = stands[node]
        right, up, left, down = ahead(node, slot, turn), ahead(node, slot + turn, -turn), ahead(node, slot + 2, -turn), ahead(node, slot - turn, turn)
        for (dx, dy), (to, its_slot, its_turn) in zip(STEPS, (right, (up[0], up[1] + up[2], -up[2]), (left[0], left[1] + 2, -left[2]), (down[0], down[1] + down[2], down[2])), strict=True):
            at = (x + dx, y + dy, its_slot % 4, its_turn)
            if stands[to] is None:
                stands[to] = at
                waiting.append(to)
            elif stands[to] != at:
                back.add(_carried(stands[to], at))
    return back


def _carried(one: tuple[int, int, int, int], other: tuple[int, int, int, int]) -> tuple[int, ...]:
    (x, y, slot, turn), (to_x, to_y, its_slot, its_turn) = one, other
    (a, c), (b, d) = STEPS[(slot - its_slot) * its_turn % 4], STEPS[(slot + turn - its_slot) * its_turn % 4]
    return a, b, c, d, to_x - a * x - b * y, to_y - c * x - d * y


def _after(one: tuple[int, ...], other: tuple[int, ...]) -> tuple[int, ...]:
    a, b, c, d, x, y = one
    e, f, g, h, u, v = other
    return a * e + b * g, a * f + b * h, c * e + d * g, c * f + d * h, a * u + b * v + x, c * u + d * v + y


def _undone(one: tuple[int, ...]) -> tuple[int, ...]:
    a, b, c, d, x, y = one
    return a, c, b, d, -(a * x + c * y), -(b * x + d * y)


def _basis(steps) -> tuple[tuple[int, int], int]:
    (a, b), c = (0, 0), 0
    for x, y in steps:
        while x:
            times = a // x
            (a, b), (x, y) = (x, y), (a - times * x, b - times * y)
        c = gcd(c, y)
        b = b % c if c else b
    return (abs(a), b if a > 0 else -b % c if c else -b), c


def _shortest(basis: tuple[tuple[int, int], int]) -> int:
    (a, b), c = basis
    best, times = c, 1
    while times * a < best:
        over = times * b % c
        best, times = min(best, times * a + min(over, c - over)), times + 1
    return best


def _least_glide(turned: tuple[int, ...], basis: tuple[tuple[int, int], int]) -> int:
    a, b, _c, _d, x, y = turned
    (one, up), over = basis
    if b:
        apart, between = x + b * y, gcd(one + b * up, over)
        return min(apart % between, -apart % between)
    along, across, steps = (y, x, ((up, one), (over, 0))) if a < 0 else (x, y, ((one, up), (0, over)))
    (step, aside), other = _basis(steps)
    near = -(along // step)
    return min(abs(along + times * step) + ((across + times * aside + more * other) % 2) for times in range(near - 2, near + 3) for more in (0, 1))


def _way_round(adj: list[set[int]], beside: list[dict[int, list[int]]]) -> tuple[int, bool]:
    back = _unrolled(adj, beside)
    shifts, turned = [one for one in back if one[:4] == STILL], [one for one in back if one[:4] != STILL]
    if turned:
        first = min(turned)
        undone = _undone(first)
        shifts = [*shifts, *(_after(_after(first, one), undone) for one in shifts), *(_after(one, undone) for one in turned), *(_after(first, one) for one in turned)]
    basis = _basis([one[4:] for one in shifts])
    if any(one[:4] != STILL for one in shifts) or basis[0][0] * basis[1] != len(adj) * (2 if turned else 1):
        raise ArithmeticError(f"a flat sheet of {len(adj)} nodes unrolls to {basis}")
    return min(_shortest(basis), _least_glide(first, basis)) if turned else _shortest(basis), not turned


def read(n: int, edges) -> dict | None:
    adj = _near(n, edges)
    degrees = {len(near) for near in adj}
    if n < 4 or min(degrees) < 3 or not _whole(adj):
        return None
    for kind in (SQUARES, TRIANGLES):
        faces = _faces(adj, kind)
        beside = _rings(int(n), adj, faces) if faces else None
        if beside is None:
            continue
        links = sum(len(near) for near in adj) // 2
        euler, flat = int(n) - links + len(faces), degrees == {FLAT_DEGREE[kind]}
        width, same = _way_round(adj, beside) if flat and kind == SQUARES else (None, _left_stays_left(faces))
        length = None if width is None else n / width
        return {"contract": CONTRACT, "dimension": 2, "faces": kind, "euler": euler, "betti": [1, 1 + int(same) - euler, int(same)], "left_stays_left": same, "name": NAMES.get((euler, same), f"closed sheet of Euler number {euler}"), "flat": flat,
                "width": width, "length": None if length is None else round(length, 2), "long": None if length is None else bool(length / width > LONG_FROM)}
    return None


def pieces(n: int, edges) -> list[dict]:
    adj, out = _near(n, edges), []
    for piece in _parts(adj):
        name = {node: at for at, node in enumerate(piece)}
        out.append({"nodes": len(piece), "sheet": read(len(piece), [(name[u], name[v]) for u in piece for v in adj[u] if u < v])})
    return sorted(out, key=lambda one: -one["nodes"])


def how_far(n: int, edges) -> dict:
    adj = _near(n, edges)
    links = [(u, v) for u, near in enumerate(adj) for v in near if u < v]
    best: dict = {}
    for kind in (SQUARES, TRIANGLES):
        on = {link: _on_the_link(adj, kind, *link) for link in links}
        off = sum(1 for found in on.values() if len(found) != 2)
        if best and off >= best["links_off"]:
            continue
        faces = sorted({_turned(face) for found in on.values() for face in found})
        beside = _beside(len(adj), faces)
        best = {"faces": kind, "count": len(faces), "links_off": off, "nodes_off": sum(1 for node, ring in enumerate(beside) if not _one_ring(ring, adj[node])), "met": faces}
    faces = best.pop("met")
    return dict(best, links=len(links), betti=betti(adj, faces))


def ending(n: int, edges) -> dict:
    edges = [(int(u), int(v)) for u, v in edges]
    if len(edges) > LINKS_A_NODE_AT_MOST * n:
        return {"contract": CONTRACT, "closed": None, "words": f"not read: {len(edges):,} links on {n:,} nodes, where {LINKS_A_NODE_AT_MOST} a node are read"}
    found = pieces(n, edges)
    closed = all(one["sheet"] is not None for one in found)
    named = [{"nodes": one["nodes"], **{key: value for key, value in (one["sheet"] or {"name": None}).items() if key not in ("contract", "dimension")}} for one in found[:PIECES_NAMED]]
    return {"contract": CONTRACT, "closed": closed, "pieces": len(found), "sheets": named, "words": words_of([one["sheet"] for one in found]), **({} if closed else {"off": how_far(n, edges)})}


def words(found: dict | None) -> str:
    if found is None:
        return "no closed sheet"
    size = "" if found["width"] is None else f", {found['width']} steps round and {found['length']:g} long"
    return f"a closed sheet of {found['faces']}: a {found['name']}{size}"


def words_of(sheets: list[dict | None]) -> str:
    if len(sheets) == 1 or not all(sheets):
        return words(sheets[0]) if len(sheets) == 1 else f"no closed sheet, {len(sheets):,} pieces"
    return f"{len(sheets)} closed sheets apart: " + "; ".join(words(one).removeprefix("a closed sheet of ") for one in sheets[:PIECES_NAMED])


__all__ = ["CONTRACT", "FLAT_DEGREE", "LINKS_A_NODE_AT_MOST", "LONG_FROM", "NAMES", "SAID", "SQUARES", "TRIANGLES", "betti", "ending", "how_far", "pieces", "read", "words", "words_of"]
