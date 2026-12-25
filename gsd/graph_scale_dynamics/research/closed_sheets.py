from __future__ import annotations

from collections import deque

CONTRACT = "gsd-closed-sheets-2"
SQUARES, TRIANGLES = "squares", "triangles"
FLAT_DEGREE = {SQUARES: 4, TRIANGLES: 6}
NAMES = {(2, True): "sphere", (1, False): "projective plane", (0, True): "torus", (0, False): "Klein bottle"}
LONG_FROM = 4.0
READ_TO, LINKS_A_NODE_AT_MOST, PIECES_NAMED = 1024, 6, 8
A_PRIME = 2 ** 31 - 1
SAID = ("a graph is a closed sheet of squares (or of triangles) where every link lies in exactly two of them and the faces round every node close into one ring: it then has two dimensions at every node, with no edge and no branch, "
        "whatever its size. Its nodes less its links plus its faces, and whether left stays left all the way round, say which closed sheet it is. A flat one, four links a node (six for triangles), is unrolled onto the plane: "
        "the shortest way round it, in steps, is its width, and its nodes over that its length. It refuses one so narrow that a way round it is itself a square. Its Betti numbers count its pieces, its ways round that no faces fill, and the closed rooms its faces shut in: 1, 2, 1 for a torus, 1, 1, 0 for a Klein bottle, "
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


def _unrolled(adj: list[set[int]], beside: list[dict[int, list[int]]]) -> list[tuple[int, int, int, int]]:
    ring = []
    for node, near in enumerate(adj):
        right = min(near)
        up, down = beside[node][right]
        ring.append([right, up, next(iter(near - {right, up, down})), down])
    place = [{other: at for at, other in enumerate(around)} for around in ring]

    def ahead(node: int, slot: int, turn: int) -> tuple[int, int, int]:
        to, side = ring[node][slot % 4], ring[node][(slot + turn) % 4]
        corner = next(other for other in beside[to][node] if other in adj[side])
        slot = (place[to][node] + 2) % 4
        return to, slot, 1 if (place[to][corner] - slot) % 4 == 1 else -1

    def state(node: int, slot: int, turn: int) -> int:
        return 8 * node + 2 * (slot % 4) + (turn > 0)

    out = []
    for node in range(len(adj)):
        for slot in range(4):
            for turn in (-1, 1):
                right, left, up, down = ahead(node, slot, turn), ahead(node, slot + 2, -turn), ahead(node, slot + turn, -turn), ahead(node, slot - turn, turn)
                out.append((state(*right), state(left[0], left[1] + 2, -left[2]), state(up[0], up[1] + up[2], -up[2]), state(down[0], down[1] + down[2], down[2])))
    return out


def _way_round(adj: list[set[int]], beside: list[dict[int, list[int]]], alike: bool) -> int:
    after, best = _unrolled(adj, beside), len(adj)
    for begin in range(1 if alike else len(adj)):
        seen, edge, steps = {(0, 0)}, [(0, 0, 8 * begin + 1)], 0
        while edge and (steps := steps + 1) < best:
            further = []
            for x, y, state in edge:
                right, left, up, down = after[state]
                for at, to in (((x + 1, y), right), ((x - 1, y), left), ((x, y + 1), up), ((x, y - 1), down)):
                    if at not in seen:
                        seen.add(at)
                        further.append((*at, to))
                        if to >> 3 == begin:
                            best = steps
            edge = further
    return best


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
        euler, same = int(n) - links + len(faces), _left_stays_left(faces)
        flat = degrees == {FLAT_DEGREE[kind]}
        width = _way_round(adj, beside, same) if flat and kind == SQUARES else None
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
    if n > READ_TO or len(edges) > LINKS_A_NODE_AT_MOST * n:
        return {"contract": CONTRACT, "closed": None, "words": f"not read: {len(edges):,} links on {n:,} nodes, where {LINKS_A_NODE_AT_MOST} a node on {READ_TO:,} are read"}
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


__all__ = ["CONTRACT", "FLAT_DEGREE", "LINKS_A_NODE_AT_MOST", "LONG_FROM", "NAMES", "READ_TO", "SAID", "SQUARES", "TRIANGLES", "betti", "ending", "how_far", "pieces", "read", "words", "words_of"]
