"""Shared tracker row clock and a priority SFX lane for register backends."""
from itertools import count
from heapq import merge
from .score import cell
from .compiler import CELL


def draws(seed):
    x = seed or 0x6D2B79F5
    while True:
        x ^= (x << 13) & 0xFFFFFFFF
        x ^= x >> 17
        x ^= (x << 5) & 0xFFFFFFFF
        yield x


def rows(score, rate, seed, detailed=False):
    rng = draws(seed)
    for index in count():
        row = index % score.rows
        if not row:
            a, b = score.orders[index // score.rows % len(score.orders)]
            pattern = b if a != b and next(rng) & 1 else a
        notes = []
        for voice in range(score.voices):
            note, wave, vol, chance = cell(score, pattern, voice, row)
            if note and (chance == 100 or next(rng) % 100 < chance):
                notes.append((voice, note, wave, vol))
        frame = (index * 15 * rate + score.bpm - 1) // score.bpm
        yield (frame,index,pattern,row,notes) if detailed else (frame,index,notes)


def effects(score, rate, seed, events):
    rng = draws(seed ^ 0x9E3779B9)
    bank = {name: (priority, ms, length, data) for name, priority, ms, length, data in score.effects}
    active = None
    for frame, name in [*events, (None, None)]:
        while active and (frame is None or tick <= frame):
            if row == length:
                yield tick, None, None
                active = None
                break
            note, wave, vol, chance = CELL.unpack_from(data, row * 4)
            if chance < 100 and next(rng) % 100 >= chance:
                note = 0
            yield tick, None, (active, note, wave, vol)
            row += 1
            tick = start + (row * ms * rate + 999) // 1000
        if name is None:
            return
        if name not in bank:
            raise ValueError(f"unknown chip effect {name}")
        if active and priority >= bank[name][0]:
            continue
        active, start, tick, row = name, frame, frame, 0
        priority, ms, length, data = bank[name]


def timeline(chip, rate, seed, events):
    from .tracker_fx import expand
    score = chip.score
    stream = rows(score, rate, seed, bool(chip.fx))
    if chip.fx:
        stream = expand(stream, chip.fx, rate, score.bpm)
    return merge(stream, effects(score, rate, seed, events), key=lambda e: e[0])
