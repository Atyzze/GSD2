"""What many pages ask for is made once and handed to all of them, pressed together once too, so that visitors cost the lab as good as nothing."""
from __future__ import annotations

import gzip
import hashlib
import threading
from collections import OrderedDict
from dataclasses import dataclass, field
from time import perf_counter

ROOM = 96 << 20  # bytes held at most
WORTH_PRESSING = 1024
REST = 5  # an answer that took long to make stands for this many times as long, so that making it never keeps the lab busy


@dataclass
class Answer:
    body: bytes
    kind: str
    more: dict = field(default_factory=dict)
    until: float = 0.0

    def __post_init__(self):
        self.tag = f'W/"{hashlib.sha256(self.body).hexdigest()[:20]}"'
        pressed = gzip.compress(self.body, 5, mtime=0) if len(self.body) >= WORTH_PRESSING and not self.kind.startswith("font/") else b""
        self.pressed = pressed if pressed and len(pressed) < 0.9 * len(self.body) else None

    @property
    def size(self) -> int:
        return len(self.body) + len(self.pressed or b"")


class Shared:
    def __init__(self, room: int = ROOM):
        self.room, self.size, self.turn = room, 0, 0
        self.held: OrderedDict[tuple, Answer] = OrderedDict()
        self.making: dict[tuple, threading.Lock] = {}
        self.lock = threading.Lock()

    def _standing(self, key: tuple) -> Answer | None:
        one = self.held.get(key)
        if one is None or perf_counter() >= one.until:
            return None
        self.held.move_to_end(key)
        return one

    def get(self, key: tuple, lasts: float, make) -> Answer:
        """make: () -> (body, its type, more headers). Of those who ask at the same time one makes it and the others wait for that one."""
        with self.lock:
            found = self._standing(key)
            if found:
                return found
            gate = self.making.setdefault(key, threading.Lock())
        with gate:
            with self.lock:
                found, turn = self._standing(key), self.turn
            if found:
                return found
            begun = perf_counter()
            try:
                answer = Answer(*make())
            finally:
                with self.lock:
                    self.making.pop(key, None)
            now = perf_counter()
            answer.until = now + max(lasts, REST * (now - begun))
            with self.lock:
                if turn == self.turn:  # else something was changed while it was made: it is told, and not kept
                    self._drop(key)
                    self.held[key] = answer
                    self.size += answer.size
                    while self.size > self.room and self.held:
                        self._drop(next(iter(self.held)))
        return answer

    def _drop(self, key: tuple) -> None:
        gone = self.held.pop(key, None)
        self.size -= gone.size if gone else 0

    def forget(self) -> None:
        """After a change, so that who made it sees it at once."""
        with self.lock:
            self.turn += 1
            for key in [key for key in self.held if key[0] != "file"]:
                self._drop(key)
