"""The lab's own reading, not one of GSD's: how many cubes a graph holds, and which flat 3D space a perfect one is.

GSD's closed-sheet reader knows two dimensions. The degree-6 law aims at three, where a graph can look right link by link and still hold
no cube at all, so its runs are read here too.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from itertools import combinations


def _near(n, edges):
    adj = [set() for _ in range(n)]
    for u, v in edges:
        adj[u].add(v)
        adj[v].add(u)
    return adj


def squares_of(adj):
    found = {}
    for a, near in enumerate(adj):
        shared = defaultdict(list)
        for b in near:
            for c in adj[b]:
                if c > a and c not in near:
                    shared[c].append(b)
        for c, both in shared.items():
            for b, d in combinations(both, 2):
                if d not in adj[b]:
                    found[_key(a, b, c, d)] = (a, b, c, d)
    return found


def _pair(a, b):
    return (a, b) if a < b else (b, a)


def _key(a, b, c, d):
    p, q = _pair(a, c), _pair(b, d)
    return (p, q) if p < q else (q, p)


def cubes_of(adj, squares):
    cubes = set()
    for a, b, c, d in squares.values():
        for x in adj[a] - {b, d}:
            if x in adj[b] or x in adj[d]:
                continue
            for y in (adj[b] & adj[x]) - {a, c}:
                if y in adj[a] or y in adj[c]:
                    continue
                for z in (adj[c] & adj[y]) - {b, d, x}:
                    if z in adj[b] or z in adj[d] or z in adj[x]:
                        continue
                    for w in (adj[d] & adj[z] & adj[x]) - {a, c, y}:
                        if w in adj[a] or w in adj[c] or w in adj[y]:
                            continue
                        cubes.add(frozenset((_key(a, b, c, d), _key(x, y, z, w), _key(a, b, y, x), _key(b, c, z, y), _key(c, d, w, z), _key(d, a, x, w))))
    return cubes


def read(n: int, edges) -> dict:
    adj = _near(n, edges)
    squares = squares_of(adj)
    cubes = cubes_of(adj, squares)
    on_link = Counter(link for a, b, c, d in squares.values() for link in (_pair(a, b), _pair(b, c), _pair(c, d), _pair(d, a)))
    on_square = Counter(face for cube in cubes for face in cube)
    links = [_pair(u, v) for u, v in edges]
    out = {"squares": len(squares), "cubes": len(cubes), "cubes_a_node": round(len(cubes) / n, 4),
           "links_in_four_squares": round(sum(on_link[link] == 4 for link in links) / max(1, len(links)), 4)}
    perfect = len(links) == 3 * n and all(len(near) == 6 for near in adj) and all(on_link[link] == 4 for link in links) and len(cubes) == n and all(on_square[key] == 2 for key in squares)
    out["space"] = _space(n, adj, squares) if perfect else None
    return out


def _space(n, adj, squares):
    beside = defaultdict(set)
    for a, b, c, d in squares.values():
        for v, x, y in ((a, b, d), (b, a, c), (c, b, d), (d, a, c)):
            beside[v, x].add(y)
            beside[v, y].add(x)
    if any(len(beside[v, x]) != 4 for v in range(n) for x in adj[v]):
        return None
    across = {(v, x): next(iter(adj[v] - beside[v, x] - {x})) for v in range(n) for x in adj[v]}
    corner = {}
    for ring in squares.values():
        for i in range(4):
            p, q, r, s = (ring[(i + j) % 4] for j in range(4))
            corner[p, q, s] = corner[p, s, q] = r

    def carried(v, frame, w):
        return tuple(across[w, v] if f == w else v if across[v, f] == w else corner[v, f, w] for f in frame)

    twisted, pieces, seen = False, 0, {}
    for begin in range(n):
        if begin in seen:
            continue
        pieces += 1
        first, used = [], set()
        for x in sorted(adj[begin]):
            if x not in used:
                first.append(x)
                used |= {x, across[begin, x]}
        seen[begin], waiting = tuple(first), [begin]
        while waiting:
            v = waiting.pop()
            for w in adj[v]:
                now = carried(v, seen[v], w)
                if w not in seen:
                    seen[w] = now
                    waiting.append(w)
                elif seen[w] != now:
                    twisted = True
    return ("a twisted flat 3D space" if twisted else "3-torus") if pieces == 1 else f"{pieces} flat 3D spaces"
