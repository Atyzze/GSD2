"""A worker is one process that makes one run after another. It holds no database: it is told a run, tells how it goes, and gives back its end."""
from __future__ import annotations

import os
import pickle
import signal
import time
import traceback
import zlib
from pathlib import Path

STATES, FILMS = "states", "films"


def state_file(data: Path, run: int) -> Path:
    return data / STATES / f"{run}.state"


def film_file(data: Path, run: int) -> Path:
    return data / FILMS / f"{run}.film"


def read_state(path: Path):
    """The lab's own files only: a pickle runs what is in it."""
    raw = path.read_bytes()
    return pickle.loads(zlib.decompress(raw) if raw[:1] == b"x" else raw)


def pack(path: Path) -> None:
    """A film that will not grow any more, made small."""
    if path.is_file():
        raw = path.read_bytes()
        if raw[:1] != b"x":
            part = path.with_name(path.name + ".part")
            part.write_bytes(zlib.compress(raw, 6))
            part.replace(path)


def work(number: int, asked, told, data: str, nice: int) -> None:
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
    try:
        os.nice(nice)
    except OSError:
        pass
    from lab import leaning, runner
    data = Path(data)
    told.put(("ready", number, None))
    while True:
        try:
            job = asked.recv()
        except EOFError:
            return
        if job is None:
            return
        run, stop = job["id"], Path(job["stop_file"])
        kept = state_file(data, run)
        try:
            state = read_state(kept) if kept.is_file() else None
        except Exception:  # noqa: BLE001
            state = None
        last, latest = [0.0], [None]

        def tell(found: dict) -> None:
            latest[0] = found
            if time.monotonic() - last[0] > 0.25:
                last[0] = time.monotonic()
                told.put(("goes", number, (run, found)))

        def looks(found: dict) -> None:
            told.put(("looks", number, (run, found)))
        job = dict(job, film=str(film_file(data, run)))
        if state is None:
            film_file(data, run).unlink(missing_ok=True)
        try:
            result, edges = runner.run(job, tell=tell, looks=looks, stop_file=stop, state=state)
            kept.unlink(missing_ok=True)
            pack(film_file(data, run))
            told.put(("done", number, (run, result, edges)))
        except runner.Stopped as stopped:
            edges = None
            if stopped.state is not None:
                kept.parent.mkdir(parents=True, exist_ok=True)
                part = kept.with_suffix(".part")
                part.write_bytes(zlib.compress(pickle.dumps(stopped.state), 3))
                part.replace(kept)
                edges = [(int(u), int(v)) for u, v in stopped.state["checkpoint"]["chains"][0]["edge_list"]]
                if latest[0] is not None:
                    seen = leaning.read(int(job["n"]), edges, job["law"])
                    latest[0] = {**latest[0], **{key: seen[key] for key in ("looks", "share", "pieces", "words")}}
            told.put(("stopped", number, (run, latest[0], edges)))
        except BaseException as failed:  # noqa: BLE001
            told.put(("failed", number, (run, f"{type(failed).__name__}: {failed}"[:600], traceback.format_exc()[-3000:])))
