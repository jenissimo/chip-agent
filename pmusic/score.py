"""Shared validated PM01 representation for tools, inspection and export."""
from dataclasses import dataclass

from .compiler import CELL, HEADER, MAGIC, MAGIC_PATCHES, MAX_PATCHES, MAX_PM02_BYTES


@dataclass(frozen=True)
class Score:
    bpm: int
    rows: int
    voices: int
    patterns: int
    orders: tuple[tuple[int, int], ...]
    cells: bytes
    effects: tuple[tuple[str, int, int, int, bytes], ...]
    patches: tuple[bytes, ...]


def decode(data: bytes) -> Score:
    if len(data) < HEADER.size:
        raise ValueError("PM01 header is truncated")
    magic, bpm, rows, patterns, effect_count, voices, orders, reserved = HEADER.unpack_from(data)
    if magic not in (MAGIC, MAGIC_PATCHES) or not 30 <= bpm <= 300:
        raise ValueError("invalid PM01 header")
    if magic == MAGIC and reserved:
        raise ValueError("invalid PM01 header")
    if magic == MAGIC_PATCHES and not 1 <= reserved <= MAX_PATCHES:
        raise ValueError("invalid PM02 patch count")
    if magic == MAGIC_PATCHES and len(data) > MAX_PM02_BYTES:
        raise ValueError("PM02 exceeds maximum size")
    if effect_count > 32 or not 1 <= rows <= 64 or not 1 <= patterns <= 32 or not 1 <= voices <= 8 or not 1 <= orders <= 64:
        raise ValueError("invalid PM01 dimensions")
    offset = HEADER.size
    order_end = offset + orders * 2
    if order_end > len(data):
        raise ValueError("PM01 order is truncated")
    sequence = tuple((data[offset + n * 2], data[offset + n * 2 + 1]) for n in range(orders))
    if any(a >= patterns or b >= patterns for a, b in sequence):
        raise ValueError("PM01 order references a missing pattern")
    cells_end = order_end + patterns * voices * rows * CELL.size
    if cells_end > len(data):
        raise ValueError("PM01 music cells are truncated")
    cells = data[order_end:cells_end]
    offset = cells_end
    effects = []
    for _ in range(effect_count):
        if offset + 19 > len(data):
            raise ValueError("PM01 SFX header is truncated")
        name_bytes = data[offset:offset + 16]
        nul = name_bytes.find(b"\0")
        if nul < 1 or any(name_bytes[nul + 1:]):
            raise ValueError("invalid PM01 SFX name")
        try:
            name = name_bytes[:nul].decode("ascii")
        except UnicodeDecodeError as exc:
            raise ValueError("invalid PM01 SFX name") from exc
        priority, step_ms, count = data[offset + 16:offset + 19]
        offset += 19
        end = offset + count * CELL.size
        if not count or not step_ms or count > 64 or end > len(data):
            raise ValueError("invalid PM01 SFX cells")
        if not name.isprintable() or " " in name or "@" in name or any(fx[0] == name for fx in effects):
            raise ValueError("invalid or duplicate PM01 SFX name")
        effects.append((name, priority, step_ms, count, data[offset:end]))
        offset = end
    patches: list[bytes] = []
    patch_count = reserved if magic == MAGIC_PATCHES else 0
    for _ in range(patch_count):
        if offset + 4 > len(data):
            raise ValueError("PM02 patch header is truncated")
        tick_ms, steps, loop, release = data[offset:offset + 4]
        end = offset + 4 + steps * 4
        if not tick_ms or not 1 <= steps <= 64 or end > len(data):
            raise ValueError("invalid PM02 patch")
        if loop != 255 and loop >= steps:
            raise ValueError("PM02 patch loop is invalid")
        if release != 255 and not 0 < release < steps:
            raise ValueError("PM02 patch release is invalid")
        if loop != 255 and release != 255 and loop >= release:
            raise ValueError("PM02 patch loop must precede release")
        for ticks, wave, transpose, level in CELL.iter_unpack(data[offset + 4:end]):
            signed_transpose = transpose - 256 if transpose >= 128 else transpose
            if not ticks or wave > 3 or not -96 <= signed_transpose <= 96 or level > 100:
                raise ValueError("invalid PM02 patch step")
        patches.append(data[offset:end])
        offset = end
    if offset != len(data):
        raise ValueError("PM01 has trailing bytes")
    for stream in (cells, *(fx[4] for fx in effects)):
        for note, wave, volume, probability in CELL.iter_unpack(stream):
            valid_wave = wave <= 3 or (magic == MAGIC_PATCHES and 128 <= wave < 128 + patch_count)
            if 1 <= note <= 127 and valid_wave and volume <= 100 and probability <= 100:
                continue
            if note not in (0, 255) or wave or volume or probability != 100:
                raise ValueError("invalid PM01 cell")
    return Score(bpm, rows, voices, patterns, sequence, cells, tuple(effects), tuple(patches))


def cell(pm: Score, pattern: int, voice: int, row: int) -> tuple[int, int, int, int]:
    offset = ((pattern * pm.voices + voice) * pm.rows + row) * CELL.size
    return CELL.unpack_from(pm.cells, offset)
