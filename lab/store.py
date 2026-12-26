"""Every run, its result and its last graph, in one SQLite file. Only the server's process writes to it."""
from __future__ import annotations

import json
import sqlite3
import struct
import threading
import time
import zlib
from pathlib import Path

from .laws import DEGREE_BEFORE

# what a run can be: queued (in line), running, paused (set aside by hand, until it is let go on), done, failed, cancelled (let go of)
OPEN = "('queued', 'running', 'paused')"
RESTS = 4  # times that a run at the lowest energy goes before the others
SCHEMA = """
CREATE TABLE IF NOT EXISTS laws (id TEXT PRIMARY KEY, at INTEGER, law TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS batches (id INTEGER PRIMARY KEY, made REAL, asked TEXT NOT NULL, note TEXT);
CREATE TABLE IF NOT EXISTS runs (id INTEGER PRIMARY KEY, batch INTEGER NOT NULL, law TEXT NOT NULL, n INTEGER NOT NULL, seed INTEGER NOT NULL, start TEXT NOT NULL, engine TEXT NOT NULL,
  sweeps INTEGER NOT NULL, seconds REAL NOT NULL, until TEXT NOT NULL, place INTEGER NOT NULL, turns INTEGER NOT NULL DEFAULT 0, first REAL NOT NULL DEFAULT 0, near INTEGER NOT NULL DEFAULT 0, rests INTEGER NOT NULL DEFAULT 0, had REAL NOT NULL DEFAULT 0, degree REAL, status TEXT NOT NULL, goes TEXT, began REAL, ended REAL, error TEXT, result TEXT, curve TEXT, edges BLOB);
CREATE INDEX IF NOT EXISTS runs_by_cell ON runs (law, n, engine, start);
CREATE TABLE IF NOT EXISTS kept (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


def packed(edges) -> bytes:
    flat = [end for pair in sorted(edges) for end in pair]
    return zlib.compress(struct.pack(f"<{len(flat)}H", *flat) if not flat or max(flat) < 65536 else b"\xff" + struct.pack(f"<{len(flat)}I", *flat), 9)


def unpacked(blob: bytes) -> list[tuple[int, int]]:
    raw = zlib.decompress(blob)
    flat = struct.unpack(f"<{(len(raw) - 1) // 4}I", raw[1:]) if len(raw) % 2 else struct.unpack(f"<{len(raw) // 2}H", raw)
    return list(zip(flat[::2], flat[1::2]))


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        with self.lock:
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA synchronous=NORMAL")
            self.db.executescript(SCHEMA)
            if "first" not in {row[1] for row in self.db.execute("PRAGMA table_info(runs)")}:
                raise SystemExit(f"{path} was made by build 1 of the lab, which this one cannot go on with. Name another folder with --data.")
            if "near" not in {row[1] for row in self.db.execute("PRAGMA table_info(runs)")}:
                self.db.execute("ALTER TABLE runs ADD COLUMN near INTEGER NOT NULL DEFAULT 0")
                self.db.execute("ALTER TABLE runs ADD COLUMN rests INTEGER NOT NULL DEFAULT 0")
                self.db.execute("UPDATE runs SET near=1, rests=1 WHERE status IN ('queued', 'running') AND json_extract(goes, '$.above')<=1e-9")
            if "had" not in {row[1] for row in self.db.execute("PRAGMA table_info(runs)")}:  # until build 12 only the processor time was kept, which is nearly the same where every worker has a core
                self.db.execute("ALTER TABLE runs ADD COLUMN had REAL NOT NULL DEFAULT 0")
                self.db.execute("UPDATE runs SET had=COALESCE(json_extract(goes, '$.cpu'), 0) WHERE goes IS NOT NULL")
            if "degree" not in {row[1] for row in self.db.execute("PRAGMA table_info(runs)")}:  # until build 15 every random start had the same mean degree
                self.db.execute("ALTER TABLE runs ADD COLUMN degree REAL")
                self.db.execute("UPDATE runs SET degree=? WHERE start='random'", (DEGREE_BEFORE,))
            self.db.execute("DROP INDEX IF EXISTS runs_in_line")
            self.db.execute("CREATE INDEX IF NOT EXISTS runs_as_they_go ON runs (status, first DESC, near DESC, turns, place, batch DESC, id)")
            self.db.execute("DROP INDEX IF EXISTS runs_by_state")
            self.db.execute("CREATE INDEX IF NOT EXISTS runs_by_start ON runs (law, n, start, engine, status)")
            self.db.execute("UPDATE runs SET status='queued', began=NULL WHERE status='running'")
            self.db.commit()

    def ask(self, sql: str, *given) -> list[dict]:
        with self.lock:
            return [dict(row) for row in self.db.execute(sql, given).fetchall()]

    def do(self, sql: str, *given) -> int:
        with self.lock:
            made = self.db.execute(sql, given)
            self.db.commit()
            return made.lastrowid if sql.lstrip().upper().startswith("INSERT") else made.rowcount

    def many(self, sql: str, rows: list[tuple]) -> None:
        with self.lock:
            self.db.executemany(sql, rows)
            self.db.commit()

    def get(self, key: str, other=None):
        found = self.ask("SELECT value FROM kept WHERE key=?", key)
        return json.loads(found[0]["value"]) if found else other

    def put(self, key: str, value) -> None:
        self.do("INSERT INTO kept (key, value) VALUES (?, ?) ON CONFLICT (key) DO UPDATE SET value=excluded.value", key, json.dumps(value))

    def add_batch(self, asked: dict, runs: list[tuple]) -> dict:
        """runs: (law, n, seed, start, engine, sweeps, seconds, until, place, degree). One already made with the same limits, or waiting, is not asked for again."""
        with self.lock:
            known = {(row["law"], row["n"], row["seed"], row["start"], row["engine"], row["sweeps"], row["seconds"], row["until"]): row["status"] for row in self.ask("SELECT law, n, seed, start, engine, sweeps, seconds, until, status FROM runs WHERE status NOT IN ('failed', 'cancelled')")}
            fresh, paused = [row for row in runs if row[:8] not in known], sum(known.get(row[:8]) == "paused" for row in runs)
            if not fresh:
                return {"batch": None, "asked": 0, "there_already": len(runs), "paused": paused}
            next_run = 1 + max(int(self.get("last_run") or 0), self.ask("SELECT COALESCE(MAX(id), 0) AS last FROM runs")[0]["last"])  # the number of a run that was deleted is not given again
            batch = self.do("INSERT INTO batches (made, asked) VALUES (?, ?)", time.time(), json.dumps(asked))
            self.db.executemany("INSERT INTO runs (id, batch, law, n, seed, start, engine, sweeps, seconds, until, place, degree, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'queued')", [(next_run + place, batch, *row) for place, row in enumerate(fresh)])
            self.db.commit()
            return {"batch": batch, "asked": len(fresh), "there_already": len(runs) - len(fresh), "paused": paused}

    def drop_runs(self, where: str, *values) -> list[int]:
        """Runs go for good, and the requests of which none is left. Their numbers are told, for the files that go by them."""
        with self.lock:
            gone = [row["id"] for row in self.ask(f"SELECT id FROM runs WHERE {where}", *values)]
            if gone:
                self.put("last_run", max(int(self.get("last_run") or 0), self.ask("SELECT MAX(id) AS last FROM runs")[0]["last"]))
                self.do(f"DELETE FROM runs WHERE {where}", *values)
            self.do("DELETE FROM batches WHERE id NOT IN (SELECT batch FROM runs)")
            return gone

    def keep_how_it_goes(self, run: int, goes: dict, edges) -> None:
        """Of a run that is set aside. One that stands at the lowest energy just then has little left to do, so it goes before the others that wait: a few times, since some flicker there for long."""
        there = goes.get("above") is not None and goes["above"] <= 1e-9
        self.do("UPDATE runs SET goes=?, edges=?, near=(? AND rests<?), rests=rests+? WHERE id=?", json.dumps(goes), packed(edges), int(there), RESTS, int(there), run)

    def finish(self, run: int, result: dict, edges) -> None:
        curve = result.pop("curve")
        self.do("UPDATE runs SET status='done', goes=NULL, first=0, ended=?, result=?, curve=?, edges=?, error=NULL WHERE id=?", time.time(), json.dumps(result), json.dumps(curve), packed(edges), run)
