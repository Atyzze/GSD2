"""The film of a run: its graph from the empty start to where it is now, one frame for each step of a scale of sweeps that grows by a fixed ratio.

Filming changes no move. Where the engines without refused moves make a run from its first move on, each call of one gives every change it made,
so a frame is the graph at exactly its move. Where one of GSD's plain engines makes the first 1,000 sweeps, it gives its graph back only at the
end of a stretch, so the stretch is cut into shorter ones there, as GSD itself cuts stretches at its looks; after that the graph is taken where
GSD records a point anyway. A film is a file that only grows: a header, then frames, each one what came and went since the one before.

It is also here, between GSD and its engines, that a run is stopped on the very move that reaches the lowest energy of its law: `Floor`.
"""
from __future__ import annotations

import math
import os
import struct
import time
import zlib
from pathlib import Path

import numpy as np

from . import laws  # noqa: F401  (puts gsd/ on the path)
from . import leaning
from graph_scale_dynamics.engine import engine as E
from graph_scale_dynamics.research import babe_course as COUNTED
from graph_scale_dynamics.research import babe_draws
from graph_scale_dynamics.services.worker import drawn_at_every_size, drawn_stretches, quiet_engines, quiet_phase as P

HEAD, FRAME = struct.Struct("<4sII"), struct.Struct("<dfBBHII")  # GF2, nodes, links' width; sweeps, energy a node, share right (0-255), length of the name, pieces, came, went
MARK = b"GF2\n"
A_DECADE = 24
FIRST = 0.05  # sweeps
SPLIT_UNTIL = 1000  # sweeps made by a plain engine, cut up for the film
LIVE_EVERY, LIVE_CALL = 0.25, 0.25  # seconds
LOOK_EVERY = 5.0  # seconds between two looks at what a running run is turning into


def marks(n: int):
    """The moves to take a frame after, for ever. Half as many for large graphs, whose films would fill a disk."""
    step, at, last = 10 ** (1 / (A_DECADE if n <= 1024 else A_DECADE // 2)), FIRST, 0
    while True:
        move = max(last + 1, round(at * n))
        yield move
        last, at = move, at * step


def frame_bytes(sweeps: float, energy: float, share: float, name: str, pieces: int, came, went) -> bytes:
    said = name.encode("utf-8")[:255]
    flat = [end for pair in sorted(came) for end in pair] + [end for pair in sorted(went) for end in pair]
    return FRAME.pack(sweeps, energy, min(255, max(0, round(255 * share))), len(said), min(65535, pieces), len(came), len(went)) + said + struct.pack(f"<{len(flat)}H", *flat)


def split(raw: bytes) -> tuple[int, list[tuple[float, bytes]]]:
    """(nodes, [(sweeps, frame as bytes)]); a frame cut short by a crash is left out."""
    if len(raw) < HEAD.size or raw[:4] != MARK:
        return 0, []
    _mark, n, _width = HEAD.unpack_from(raw)
    at, out = HEAD.size, []
    while at + FRAME.size <= len(raw):
        sweeps, _energy, _share, letters, _pieces, came, went = FRAME.unpack_from(raw, at)
        end = at + FRAME.size + letters + 4 * (came + went)
        if end > len(raw):
            break
        out.append((sweeps, raw[at:end]))
        at = end
    return n, out


def links_of(frame: bytes) -> tuple[list, list]:
    _sweeps, _energy, _share, letters, _pieces, came, went = FRAME.unpack_from(frame)
    flat = struct.unpack_from(f"<{2 * (came + went)}H", frame, FRAME.size + letters)
    pairs = list(zip(flat[::2], flat[1::2]))
    return pairs[:came], pairs[came:]


def read_raw(path: Path) -> bytes:
    try:
        raw = path.read_bytes()
    except OSError:
        return b""
    return zlib.decompress(raw) if raw[:1] == b"x" else raw


def graph_after(frames) -> set:
    held: set = set()
    for _sweeps, frame in frames:
        came, went = links_of(frame)
        held.difference_update(went)
        held.update(came)
    return held


def sweeps_of(frame: bytes) -> float:
    return FRAME.unpack_from(frame)[0]


def told_of(frame: bytes) -> tuple[str, float]:
    """What the graph of a frame looked like, and how much of it was right."""
    _sweeps, _energy, share, letters, _pieces, _came, _went = FRAME.unpack_from(frame)
    return frame[FRAME.size:FRAME.size + letters].decode("utf-8"), share / 255


def ended_in(frames: list[bytes], n: int, edges, told: dict, law: dict) -> list[bytes]:
    """The film with the graph that the run is known to stand at as its last frame, where it does not end in it already."""
    last = {(a, b) if a < b else (b, a) for a, b in edges}
    held = graph_after((0.0, frame) for frame in frames)
    if frames and held == last:
        return frames
    looks = leaning.read(n, last, law)
    sweeps = max(float(told.get("sweeps") or 1.0), sweeps_of(frames[-1]) if frames else 0.0)
    return [*frames, frame_bytes(sweeps, looks["energy"] / n, looks["share"], "" if looks["looks"] == leaning.OPEN else looks["looks"], looks["pieces"], last - held, held - last)]


def read_now(path: Path) -> dict | None:
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    sweeps, count = struct.unpack_from("<dI", raw)
    return {"sweeps": sweeps, "links": struct.unpack_from(f"<{2 * count}H", raw, 12)}


class AtTheFloor(Exception):
    """The run has just made the move that brings it to the lowest energy its law can have. That is its end."""

    def __init__(self, moves: int, edges, energy: float):
        super().__init__("the lowest energy")
        self.moves, self.edges, self.energy = moves, edges, energy


def energy_of(spec: dict, n: int, edges) -> float:
    """The energy of a graph, counted anew. GSD's own count goes link by link and takes longer than a whole call of an engine where the graph is large; for laws of links, squares and their overlaps its counter in C does it."""
    if COUNTED.covers(spec):
        [row], [degrees] = COUNTED.told(n, np.asarray(edges, dtype=np.int32).reshape(-1, 2), asked=(COUNTED.SHAPES,))
        return float(sum(term["energy_component"] for term in COUNTED.terms_of(spec, n, dict(zip(COUNTED.TOLD, row.tolist(), strict=True)), degrees)))
    return float(E.configuration_energy(spec, n, [(int(a), int(b)) if a < b else (int(b), int(a)) for a, b in edges]))


class Floor:
    """Looks at every accepted move of the engines that make no refused one, and at each cut of the plain ones."""

    CALLS_KEPT = 4  # GSD goes back by one call at most: past the last point it recorded it makes the same moves again

    def __init__(self):
        self.level = None
        self.heard = None  # told of every point GSD records, where the race asks for it

    def set(self, level: float | None, spec: dict | None = None) -> None:
        self.level, self.spec = level, spec
        self.saved()

    def saved(self) -> None:
        """GSD has just saved the run: what the lab counts and keeps of it begins anew here."""
        self.rows, self.calls, self.before = [], [], 0

    @property
    def changes(self) -> int:
        """The moves accepted since the run was last saved."""
        return self.before + sum(len(whens) for whens in self.calls)

    def made(self, last, whens) -> None:
        """What one call made, going on from the move `last`. Moves that were made before from there on are made again, not once more."""
        if self.level is None:
            return
        last, whens = float(last or 0), np.asarray(whens, dtype=float)
        while self.calls and self.calls[-1][0] > last:
            self.calls.pop()
        if self.calls:
            self.calls[-1] = self.calls[-1][self.calls[-1] <= last]
        if len(whens):
            self.calls.append(whens)
        while len(self.calls) > self.CALLS_KEPT:
            self.before += len(self.calls.pop(0))

    def met(self, energy: float) -> bool:
        return self.level is not None and energy <= self.level + 1e-6 * max(1.0, abs(self.level))

    def stands(self, n: int, edges, last) -> float | None:
        """Before a call of an engine: the energy of the graph it begins with. Where that is the lowest, the run ends here, at the move `last`."""
        if self.level is None:
            return None
        energy = energy_of(self.spec, n, edges)
        if self.met(energy):
            raise AtTheFloor(int(last or 0), [(int(a), int(b)) for a, b in edges], energy)
        return energy

    def first(self, energy: float | None, prices) -> int | None:
        """After a call: which of its moves was the first to reach the floor. The caller gives GSD the run up to that move only, and `stands` ends it at the next call.
        Not at once: GSD may still turn to another engine before that move, and then the run never made it."""
        if energy is None or not len(prices):
            return None
        there = np.flatnonzero(energy + np.cumsum(np.asarray(prices, dtype=float)) <= self.level + 1e-6 * max(1.0, abs(self.level)))
        return int(there[0]) if len(there) else None


FLOOR = Floor()


class Camera:
    """One a worker's process. `roll` before a run, `cut` after it."""

    def __init__(self):
        self.on = self.each_call = False  # each_call: the frames are taken from what each call of an engine gives, not where GSD records a point
        self.watched = self.file = self.teller = None
        self.told = 0.0

    def roll(self, *, n: int, law: dict, path: Path | None, watched: Path | None = None, now: Path | None = None) -> None:
        self.n, self.law, self.path = n, law, path
        self.watched, self.now, self.looked, self.shown, self.eyes = watched, now, 0.0, 0.0, False
        self.held, self.last = set(), 0
        self.file = None
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            raw = read_raw(path)
            _n, frames = split(raw)
            good = HEAD.size + sum(len(frame) for _sweeps, frame in frames)
            if not frames:
                path.write_bytes(HEAD.pack(MARK, n, 2))
            elif good != len(raw) or path.stat().st_size != good:
                path.write_bytes(raw[:good])
            self.held = graph_after(frames)
            self.last = round(frames[-1][0] * n) if frames else 0
            self.file = path.open("ab")
        self.told = 0.0
        self.marks = marks(n)
        self.next = next(self.marks)
        while self.next <= self.last:
            self.next = next(self.marks)
        self.on = True

    def cut(self) -> None:
        self.on = False
        self.watched = self.teller = None
        if self.file is not None:
            self.file.close()
            self.file = None

    def due(self, moves: int) -> bool:
        return self.on and moves >= self.next

    def shot(self, moves: int, edges, energy: float, last: bool = False) -> None:
        """The graph after so many moves."""
        if not self.on or moves < self.last or (moves < self.next and not last):
            return
        graph = {(a, b) if a < b else (b, a) for a, b in edges}
        if last and moves <= self.last and graph == self.held:
            return
        if self.file is not None:
            looks = leaning.read(self.n, graph, self.law)
            name = "" if looks["looks"] == leaning.OPEN else looks["looks"]
            self.file.write(frame_bytes(moves / self.n, energy / self.n, looks["share"], name, looks["pieces"], graph - self.held, self.held - graph))
            self.file.flush()
            self.held = graph
        self.last = moves
        while self.next <= moves:
            self.next = next(self.marks)

    def through(self, spec: dict, edges, energy: float | None, whens, prices, who, reach: float) -> None:
        """One call of an engine that gives every change it made: from these edges on, as far as the move `reach`."""
        if not self.on or not self.each_call or self.next > reach and (self.teller is None or time.monotonic() - self.told < LOOK_EVERY):
            return
        held, done = P.Edges(self.n, drawn_stretches.pairs(edges)), 0
        energy = energy_of(spec, self.n, held.listed) if energy is None else energy

        def on_to(to: int) -> None:
            nonlocal done, energy
            for kind, a, b, c, d in who[done:to]:
                held.change(P.Q.KINDS[kind], a, b, c, d)
            energy += float(np.sum(prices[done:to]))
            done = to
        while self.next <= reach:
            at = self.next
            on_to(int(np.searchsorted(whens, at, side="right")))
            self.shot(at, held.listed, energy)
            if self.next <= at:
                break
        on_to(len(whens))
        self.tell(int(whens[-1]) if len(whens) else int(self.last), held.listed, energy)

    def tell(self, moves: int, edges, energy: float) -> None:
        """Every few seconds, what the graph looks like now."""
        if self.teller is None or time.monotonic() - self.told < LOOK_EVERY:
            return
        looks = leaning.read(self.n, edges, self.law)
        self.teller({"sweeps": round(moves / self.n), "energy_a_node": round(energy / self.n, 6), "links": len(edges), **{key: looks[key] for key in ("looks", "share", "pieces", "words")}})
        self.told = time.monotonic()

    # ---- somebody watches: the graph as it is now, several times a second

    def watching(self) -> bool:
        if self.watched is None:
            return False
        if time.monotonic() - self.looked > 0.3:
            self.looked = time.monotonic()
            self.eyes = os.path.exists(self.watched)
        return self.eyes

    def show(self, moves: float, edges) -> None:
        self.shown = time.monotonic()
        flat = [int(end) for pair in edges for end in pair]
        part = self.now.with_suffix(".part")
        part.write_bytes(struct.pack("<dI", moves / self.n, len(flat) // 2) + struct.pack(f"<{len(flat)}H", *flat))
        part.replace(self.now)


CAMERA = Camera()


class Filmed:
    """One of GSD's plain engines, its first sweeps cut into short stretches so that the camera sees the graph between them."""

    def __init__(self, runner):
        self.runner = runner

    def __getattr__(self, name):
        return getattr(self.__dict__["runner"], name)

    def __call__(self, ctx, rng, state, energy, points, *, start_move=0, segment_start=None, late_from_move=None, accounting=None, **more):
        n, total, start = int(ctx.n), int(ctx.total_moves), int(start_move)
        begin = start if segment_start is None else int(segment_start)
        if not CAMERA.on or start >= min(total, SPLIT_UNTIL * n):
            return self.runner(ctx, rng, state, energy, points, start_move=start_move, segment_start=segment_start, late_from_move=late_from_move, accounting=accounting, **more)
        cuts = sorted({at for at in self._marks(n, start, total)} | {total} | ({int(late_from_move)} if late_from_move is not None and start < int(late_from_move) < total else set()))
        held = {key: more.pop(key, None) for key in ("attempted", "proposed", "accepted", "trajectory", "late_change", "peak_edge_count")}
        ended = None
        try:
            for end in cuts:
                part = None if accounting is None else E.new_accounting()
                ctx.total_moves = end
                arm = None if late_from_move is None or not start <= int(late_from_move) < end else int(late_from_move)
                state, energy, trajectory, attempted, proposed, accepted, late_change, peak, ended = self.runner(
                    ctx, rng, state, energy, max(1, round(points * (end - start) / max(1, total - begin))), start_move=start, segment_start=start, late_from_move=arm, accounting=part, **held, **more)
                held = {"attempted": attempted, "proposed": proposed, "accepted": accepted, "trajectory": trajectory, "late_change": late_change, "peak_edge_count": peak}
                if part is not None:
                    P.merged(accounting, part)
                    if part["last_decrease_move"] is not None:
                        accounting["last_decrease_move"] = part["last_decrease_move"]
                if ended is not None:
                    break
                start = end
                if CAMERA.due(end):
                    CAMERA.shot(end, state.edge_list, float(energy))
                if FLOOR.met(float(energy)):
                    raise AtTheFloor(end, list(state.edge_list), float(energy))
        finally:
            ctx.total_moves = total
        return state, energy, held["trajectory"], held["attempted"], held["proposed"], held["accepted"], held["late_change"], held["peak_edge_count"], ended

    @staticmethod
    def _marks(n: int, start: int, total: int):
        for at in marks(n):
            if at >= min(total, SPLIT_UNTIL * n):
                return
            if at > start:
                yield at


STILL_LIVELY = 0.01  # of all moves tried, those made. No run from the empty graph goes to the engines that weigh every move before it is under 0.003


class FromTheFirstMove(drawn_at_every_size.AtEverySize):
    """GSD's newest setting: where the fastest engines cover the law, a run is made without its refused moves from the first move on, and only else by a plain engine first."""

    def _weighed(self, ctx, held, at, stands):
        """Which engine goes on. A run that was saved right after this was settled goes on by what was settled: asked again it would know nothing of the changes before, and could choose otherwise."""
        if stands is not None and int(stands["look"]) == int(at):
            return stands
        found = super()._weighed(ctx, held, at, stands)
        if found is None or found[drawn_at_every_size.BY] != drawn_at_every_size.LISTS:
            return found
        # A random graph with many links to a node, soon after its start: moves are dear to draw there, but the engines that weigh every move cannot hold it and take seconds a change. As long as so many moves are still made, the plain engine is the quick one, until the next look.
        chance, _by = quiet_engines.chance(ctx.candidate_spec, int(ctx.n), drawn_at_every_size.W.pairs(held.edges_now()), enough=1 / STILL_LIVELY)
        return None if chance is not None and chance >= STILL_LIVELY else found

    def _stretch(self, *given, **more):
        CAMERA.each_call = True
        try:
            return super()._stretch(*given, **more)
        finally:
            CAMERA.each_call = False


def _kept_point(own):
    def point(spec, n, move, row, degrees, energy, *more):
        if FLOOR.level is not None:
            FLOOR.rows.append({"move": int(move), "energy": float(energy), "mean_degree": 2.0 * int(row["edges"]) / int(n)})
            if FLOOR.heard is not None:
                FLOOR.heard(int(move), float(energy))
        return own(spec, n, move, row, degrees, energy, *more)
    return point


drawn_at_every_size.point = _kept_point(drawn_at_every_size.point)


def _point(own):
    def point(self, move, edges, energy, counts, before):
        if CAMERA.due(int(move) + 1):
            CAMERA.shot(int(move) + 1, edges, float(energy))
        if CAMERA.on:
            CAMERA.tell(int(move) + 1, edges, float(energy))
        if FLOOR.level is not None:
            FLOOR.rows.append({"move": int(move), "energy": float(energy), "mean_degree": 2.0 * len(edges) / int(self.ctx.n if hasattr(self, "ctx") else CAMERA.n)})
            if FLOOR.heard is not None:
                FLOOR.heard(int(move), float(energy))
        return own(self, move, edges, energy, counts, before)
    return point


P.Course.point = _point(P.Course.point)


def _seen_lists(make):
    """GSD's list engines, watched: short calls while somebody looks, and the graph shown between them."""
    last = {"contract": None}

    def run(spec, n, edges, key, *, stop_file=None, seconds, **more):
        # GSD's engines look for the stop file a while into a call. A graph that flickers makes its 16,384 changes sooner than that, call after call, and is deaf to it: look before each call too.
        if stop_file is not None and last["contract"] is not None and os.path.exists(stop_file):
            return {"contract": last["contract"], "log": [], "ended": "stopped", "events": 0, "edges": edges, "last": more.get("last") or 0}
        eyes = CAMERA.on and CAMERA.watching()
        energy = FLOOR.stands(n, edges, more.get("last"))
        made = make(spec, n, edges, key, stop_file=stop_file, seconds=min(seconds, LIVE_CALL) if eyes else seconds, **more)
        last["contract"] = made["contract"]
        there = FLOOR.first(energy, [change for _when, change, _what in made["log"]])
        if there is not None:  # the same call once more, to that move
            made = dict(make(spec, n, edges, key, stop_file=stop_file, seconds=math.inf, **{**more, "moves_to": float(made["log"][there][0])}), ended="events")
        whens = np.array([when for when, _change, _what in made["log"]], dtype=float)
        FLOOR.made(more.get("last"), whens)
        CAMERA.through(spec, edges, energy, whens, [change for _when, change, _what in made["log"]], [what for _when, _change, what in made["log"]], _reach(made, more))
        if eyes and made["log"] and time.monotonic() - CAMERA.shown > LIVE_EVERY:
            now = P.Edges(n, edges)
            for _when, _change, (kind, a, b, c, d) in made["log"]:
                now.change(P.Q.KINDS[kind], a, b, c, d)
            CAMERA.show(float(made["log"][-1][0]), now.listed)
        return made
    return run


def _reach(made: dict, given: dict) -> float:
    """As far as a call tells what the graph was."""
    return float(given["moves_to"]) if made["ended"] in ("target", "at_rest") else float(made["last"])


quiet_engines.run = _seen_lists(quiet_engines.run)


def _seen_draws(make):
    def run(spec, n, edges, key, *, seconds=None, **more):
        eyes, given = seconds is not None and CAMERA.on and CAMERA.watching(), {} if seconds is None else {"seconds": seconds}
        if more.get("log") != "arrays":  # a question about its chances, not a stretch of a run
            return make(spec, n, edges, key, **given, **more)
        energy = FLOOR.stands(n, edges, more.get("last"))
        made = make(spec, n, edges, key, **(dict(given, seconds=min(seconds, LIVE_CALL)) if eyes else given), **more)
        there = FLOOR.first(energy, made["arrays"][1])
        if there is not None:  # the same call once more, to that move
            made = dict(make(spec, n, edges, key, **{**more, "moves_to": float(made["arrays"][0][there])}), ended="events")
        FLOOR.made(more.get("last"), made["arrays"][0])
        CAMERA.through(spec, edges, energy, *made["arrays"][:2], made["who"].tolist() if CAMERA.each_call else (), _reach(made, more))
        if not eyes:
            return made
        if made.get("events") and time.monotonic() - CAMERA.shown > LIVE_EVERY:
            CAMERA.show(float(made["last"]), made["edges"])
        return made
    return run


babe_draws.run = _seen_draws(babe_draws.run)
assert drawn_stretches.D is drawn_at_every_size.D is drawn_at_every_size.L.D is babe_draws and drawn_at_every_size.quiet_engines is quiet_engines and math.isfinite(FIRST)
