"""Resolve one PM01 music traversal, retaining the original effect bank."""
from .compiler import HEADER, MAX_PATTERNS
from .score import decode
from .timeline import draws


def freeze(data: bytes, seed: int) -> bytes:
    if not 0 <= seed < 2**32:
        raise ValueError("freeze seed must be an unsigned 32-bit integer")
    rng = draws(seed)
    score = decode(data)
    rows, voices = score.rows, score.voices
    start = HEADER.size + len(score.orders) * 2
    end = start + len(score.cells)
    stride = rows * voices * 4
    unique = {}
    out = bytearray(data[:HEADER.size])
    for a, b in score.orders:
        idx = b if a != b and next(rng) & 1 else a
        offset = start + idx * stride
        pattern = bytearray(data[offset:offset + stride])
        for row in range(rows):
            for cell in range(row * 4, stride, rows * 4):
                chance = pattern[cell + 3]
                if chance != 100:
                    if next(rng) % 100 >= chance:
                        pattern[cell:cell + 3] = b"\0\0\0"
                    pattern[cell + 3] = 100
        fixed = unique.setdefault(bytes(pattern), len(unique))
        if fixed >= MAX_PATTERNS:
            raise ValueError("more than 32 distinct patterns after freezing, shorten the order")
        out.extend((fixed, fixed))
    out[7] = len(unique)
    return bytes(out) + b"".join(unique) + data[end:]
