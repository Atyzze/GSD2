from __future__ import annotations

import random
from dataclasses import dataclass

from graph_scale_dynamics.engine.boundary import OutsideCoverage

CONTRACT = "gsd-random-sources-1"
WORDS = 624
WORD = 0xFFFFFFFF
SAID = ("where a run's random numbers come from. A source is a stream of 32-bit words; how a move turns words into a node, an edge or a chance is the same for every source, so another source is the same law of motion on other numbers. "
        "A source has seeds of its own, so a run's seed says its source, and no two runs of one law, size, start and seed can differ by it. A record that names none is from before 1145, when every run was made on the Mersenne Twister")
KEY, KEY_IN_RECORDS = "draws_from", "random_source"
PHILOX_FROM, PHILOX_UNTIL = 1_000_000_000, 2_000_000_000
PHILOX_NAME = (0x6C696870, 0x3478786F, 0x2D323378)
PHILOX_ROUNDS, PHILOX_TIMES, PHILOX_STEPS = 10, (0xD2511F53, 0xCD9E8D57), (0x9E3779B9, 0xBB67AE85)


@dataclass(frozen=True)
class Source:
    name: str
    said: str
    seeds: tuple[int, int]
    first_words: tuple[int, ...]


class Philox(random.Random):
    def __init__(self, seed: int = 0):
        super().__init__(0)
        self._seeded(int(seed))

    def _seeded(self, seed: int) -> None:
        words = [(seed >> (32 * at)) & WORD for at in range(4)]
        self._state = [words[0], words[1], 0, 0, words[2], words[3], *PHILOX_NAME] + [0] * (WORDS - 9)
        self._index = 0
        self._words = philox_words(self._state)
        self.gauss_next = None

    def seed(self, a=None, version=2) -> None:
        if hasattr(self, "_state"):
            self._seeded(int(a or 0))

    def word(self) -> int:
        if self._index >= WORDS:
            low = self._state[2] + (self._state[3] << 32) + WORDS // 4
            self._state[2], self._state[3] = low & WORD, (low >> 32) & WORD
            self._words, self._index = philox_words(self._state), 0
        self._index += 1
        return self._words[self._index - 1]

    def random(self) -> float:
        high, low = self.word() >> 5, self.word() >> 6
        return (high * 67108864.0 + low) * (1.0 / 9007199254740992.0)

    def getrandbits(self, k: int) -> int:
        found = shift = 0
        while k > 0:
            word = self.word()
            found |= (word if k >= 32 else word >> (32 - k)) << shift
            k, shift = k - 32, shift + 32
        return found

    def getstate(self) -> tuple:
        return 3, (*self._state, self._index), None

    def setstate(self, state) -> None:
        _version, words, _gauss = state
        if not is_philox(words) or len(words) != WORDS + 1:
            raise ValueError("the random state is not Philox's: a chain goes on from the source it began on")
        self._state, self._index = [int(word) for word in words[:WORDS]], int(words[WORDS])
        self._words = philox_words(self._state)


def philox_block(counter: tuple[int, int, int, int], key: tuple[int, int]) -> tuple[int, int, int, int]:
    (a, b, c, d), (k, m) = counter, key
    for _round in range(PHILOX_ROUNDS):
        first, second = PHILOX_TIMES[0] * a, PHILOX_TIMES[1] * c
        a, b, c, d = (second >> 32) ^ b ^ k, second & WORD, (first >> 32) ^ d ^ m, first & WORD
        k, m = (k + PHILOX_STEPS[0]) & WORD, (m + PHILOX_STEPS[1]) & WORD
    return a, b, c, d


def philox_words(state) -> list[int]:
    key, low, out = (state[0], state[1]), state[2] + (state[3] << 32), []
    for at in range(WORDS // 4):
        count = low + at
        out.extend(philox_block((count & WORD, (count >> 32) & WORD, state[4], state[5]), key))
    return out


TWISTER, PHILOX = "mt19937", "philox4x32-10"
SOURCES = {
    TWISTER: Source(TWISTER, "the Mersenne Twister, as Python's random.Random seeds it and draws from it", (0, PHILOX_FROM), (3499211612, 581869302, 3890346734, 3586334585)),
    PHILOX: Source(PHILOX, "Philox 4x32 with ten rounds (Salmon and others, 2011): a counter scrambled under a key, with no state but the count", (PHILOX_FROM, PHILOX_UNTIL), (0x6627E8D5, 0xE169C58D, 0xBC57AC4C, 0x9B00DBD8)),
}


def source_of(seed) -> str:
    return next((name for name, source in SOURCES.items() if source.seeds[0] <= int(seed or 0) < source.seeds[1]), TWISTER)


def of_record(row: dict) -> str:
    return str(row.get(KEY_IN_RECORDS) or source_of(row.get("seed")))


def first_seed(name: str) -> int:
    if name not in SOURCES:
        raise ValueError(f"no random source is named {name!r}: this build has {', '.join(SOURCES)}")
    return SOURCES[name].seeds[0]


def next_seed(name: str, taken) -> int:
    first, until = first_seed(name), SOURCES[name].seeds[1]
    return 1 + max((int(seed) for seed in taken if first <= int(seed) < until), default=first - 1)


def of_limits(limits: dict | None) -> str:
    return str((limits or {}).get(KEY) or TWISTER)


def is_philox(words) -> bool:
    return tuple(int(word) for word in words[6:9]) == PHILOX_NAME


def drawn_from(numbers) -> str:
    return PHILOX if is_philox(numbers.getstate()[1]) else TWISTER


def begun(numbers: random.Random) -> Philox:
    own = Philox(0)
    held = numbers.getstate()
    if is_philox(held[1]):
        own.setstate(held)
        return own
    own.seed(numbers.getrandbits(128))
    return own


class FromPhilox:
    def __init__(self, runner):
        self.runner = runner

    def _on(self, numbers, run):
        own = begun(numbers)
        try:
            return run(own)
        finally:
            numbers.setstate(own.getstate())

    def __call__(self, ctx, numbers, *given, **named):
        return self._on(numbers, lambda own: self.runner(ctx, own, *given, **named))

    def init_random_graph(self, ctx, numbers, state, energy, target_edges):
        inner = getattr(self.runner, "init_random_graph", None) or grown_at_random
        return self._on(numbers, lambda own: inner(ctx, own, state, energy, target_edges))

    def __getattr__(self, name):
        return getattr(self.__dict__["runner"], name)


def grown_at_random(ctx, numbers, state, energy, target_edges):
    while len(state.edges) < target_edges:
        u, v = state.sample_non_edge(numbers)
        deltas, delta_h = ctx.apply_edge(state, u, v, True, energy)
        state.apply(u, v, True, deltas)
        energy += delta_h
    return state, energy


def runner_for(seed: int, runner, draws, engine: str):
    source = source_of(seed)
    if source not in draws:
        raise OutsideCoverage(f"seed {seed} is one of {source}'s, and the {engine} engine draws from {', '.join(draws)} only")
    return FromPhilox(runner) if source == PHILOX else runner


__all__ = ["CONTRACT", "KEY_IN_RECORDS", "PHILOX", "SAID", "SOURCES", "TWISTER", "FromPhilox", "KEY", "Philox", "begun", "drawn_from", "first_seed", "next_seed", "of_limits", "of_record", "philox_block",
           "runner_for", "source_of"]
