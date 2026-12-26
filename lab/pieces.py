"""What an ended graph is made of: its pieces, the largest first, and of each which closed surface it is and how many nodes it has; of a flat one also how many steps it is round and how long.

At the lowest energy of the degree-4 law every piece is flat and closed, and there are two such surfaces: the torus and the Klein bottle. So the list of pieces says all there is to say.

Round is the shortest way round that brings left back as left. On a torus every way does. A Klein bottle also has ways that come back mirrored; its shortest is often one of those, and only when
it is gone round twice is one back as one left, so the steps of GSD's reader (`width`, the shortest of all) can be half of what the surface is round. Length is the nodes over the steps round. Steps go
along the links: a way round that runs across the squares takes up to 1.4 times as many as it is long, so a thick piece can come out longer round than it is long.
A piece more than four times as long as it is round is thin: a walk on it soon finds only one direction left, and the dimension probes read it as a line.
"""
from __future__ import annotations

from . import ROOT  # noqa: F401  (puts gsd/ on the path)
from graph_scale_dynamics.research import closed_sheets as S

THIN = S.LONG_FROM


def _round(n: int, edges) -> int:
    """The shortest way round a flat piece that is no mirror."""
    adj = S._near(n, edges)
    back = S._unrolled(adj, S._rings(n, adj, S._faces(adj, S.SQUARES)))
    shifts, turned = [one for one in back if one[:4] == S.STILL], [one for one in back if one[:4] != S.STILL]
    if turned:
        first = min(turned)
        undone = S._undone(first)
        shifts = [*shifts, *(S._after(S._after(first, one), undone) for one in shifts), *(S._after(one, undone) for one in turned), *(S._after(first, one) for one in turned)]
    return S._shortest(S._basis([one[4:] for one in shifts]))


def surface(sheet: dict) -> str:
    """The name of one closed surface, by its Euler number and whether left stays left."""
    if sheet["euler"] in (2, 1, 0):
        return sheet["name"]
    return f"\u03c7 = \u2212{-sheet['euler']}, {'two' if sheet['left_stays_left'] else 'one'}-sided"


def of(n: int, edges) -> list[dict] | None:
    """The pieces, or None where one of them is no closed sheet."""
    adj, found = S._near(n, edges), []
    for piece in sorted(S._parts(adj), key=len, reverse=True):
        name = {node: at for at, node in enumerate(piece)}
        own = [(name[u], name[v]) for u in piece for v in adj[u] if u < v]
        sheet = S.read(len(piece), own)
        if sheet is None:
            return None
        one = {"is": surface(sheet), "nodes": len(piece)}
        if sheet["width"] is not None:
            steps = sheet["width"] if sheet["left_stays_left"] else _round(len(piece), own)
            one.update(round=steps, long=round(len(piece) / steps, 1), thin=len(piece) > THIN * steps * steps)
        found.append(one)
    return found


def words(found: list[dict] | None) -> str:
    """torus 158 (6 x 26.3) + torus 98 (9 x 10.9): what it is, its nodes, and round by long."""
    return " + ".join(f"{one['is']} {one['nodes']}" + (f" ({one['round']} x {one['long']:g})" if one.get("round") else "") for one in found or [])


def is_thin(result: dict) -> bool:
    """Of a run that ended: is its largest piece thin? That is the one the probes read."""
    return bool(result.get("made_of")) and bool(result["made_of"][0].get("thin"))
