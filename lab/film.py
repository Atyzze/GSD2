"""The film of a run: its graph from the empty start to where it is now, one frame for each step of a scale of sweeps that grows by a fixed ratio.

Filming changes no move. The first 1,000 sweeps are made by one of GSD's plain engines, which gives its graph back only at the end of a
stretch, so the stretch is cut into shorter ones there, as GSD itself cuts stretches at its looks. After that the graph is taken where GSD
records a point anyway. A film is a file that only grows: a header, then frames, each one what came and went since the one before.
"""
from __future__ import annotations

import math
import os
import struct
import time
import zlib
from pathlib import Path

from . import laws  # noqa: F401  (puts gsd/ on the path)
from . import leaning
from graph_scale_dynamics.engine import engine as E
from graph_scale_dynamics.research import babe_draws
from graph_scale_dynamics.services.worker import drawn_stretches, quiet_engines, quiet_phase as P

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


class Camera:
    """One a worker's process. `roll` before a run, `cut` after it."""

    def __init__(self):
        self.on = False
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


def _point(own):
    def point(self, move, edges, energy, counts, before):
        if CAMERA.due(int(move) + 1):
            CAMERA.shot(int(move) + 1, edges, float(energy))
        if CAMERA.on:
            CAMERA.tell(int(move) + 1, edges, float(energy))
        return own(self, move, edges, energy, counts, before)
    return point


P.Course.point = _point(P.Course.point)


def _seen_lists(make):
    """GSD's list engines, watched: short calls while somebody looks, and the graph shown between them."""
    last = {"contract": None}

    def run(spec, n, edges, key, *, stop_file=None, seconds, **more):
        # GSD's engines look for the stop file a while into a call. A graph that flickers makes its 16,384 changes sooner than that, call after call, and is deaf to it: look before each call too.
        if stop_file is not None and last["contract"] is not None and os.path.exists(stop_file):
            return {"contract": last["contract"], "log": [], "ended": "stopped"}
        eyes = CAMERA.on and CAMERA.watching()
        made = make(spec, n, edges, key, stop_file=stop_file, seconds=min(seconds, LIVE_CALL) if eyes else seconds, **more)
        last["contract"] = made["contract"]
        if eyes and made["log"] and time.monotonic() - CAMERA.shown > LIVE_EVERY:
            now = P.Edges(n, edges)
            for _when, _change, (kind, a, b, c, d) in made["log"]:
                now.change(P.Q.KINDS[kind], a, b, c, d)
            CAMERA.show(float(made["log"][-1][0]), now.listed)
        return made
    return run


quiet_engines.run = _seen_lists(quiet_engines.run)


def _seen_draws(make):
    def run(spec, n, edges, key, *, seconds=None, **more):
        if seconds is None or not CAMERA.on or not CAMERA.watching():
            return make(spec, n, edges, key, **({} if seconds is None else {"seconds": seconds}), **more)
        made = make(spec, n, edges, key, seconds=min(seconds, LIVE_CALL), **more)
        if made.get("events") and time.monotonic() - CAMERA.shown > LIVE_EVERY:
            CAMERA.show(float(made["last"]), made["edges"])
        return made
    return run


babe_draws.run = _seen_draws(babe_draws.run)
assert drawn_stretches.D is babe_draws and math.isfinite(FIRST)
