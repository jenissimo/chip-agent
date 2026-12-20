"""Compact PM01 score inspection for people and authoring agents."""

from __future__ import annotations

from .compiler import SourceMap, compile_text_with_map
from .score import cell, decode


def _warning(pattern: str | None, voice: str | None, row: int | None,
             bar: int | None, line: int | None, code: str, message: str) -> dict:
    return {
        "pattern": pattern, "voice": voice, "row": row, "bar": bar,
        "line": line, "code": code, "message": message,
    }


def _patch_description(raw: bytes, name: str, line: int | None,
                       step_lines: tuple[int, ...] | None = None) -> dict:
    tick_ms, count, loop, release = raw[:4]
    steps = []
    wave_names = ("pulse", "triangle", "saw", "noise")
    for index in range(count):
        ticks, wave, transpose, level = raw[4 + index * 4:8 + index * 4]
        steps.append({"index": index + 1, "ticks": ticks, "wave": wave_names[wave],
                      "transpose": transpose - 256 if transpose >= 128 else transpose,
                      "level": level,
                      "line": None if step_lines is None else step_lines[index]})
    return {"name": name, "line": line, "tick_ms": tick_ms, "steps": steps,
            "loop": None if loop == 255 else loop + 1,
            "release": None if release == 255 else release + 1}


def describe(data: bytes, source: str | None = None) -> dict:
    """Describe PM01, retaining source locations only when matching source is supplied."""
    score = decode(data)
    rows, pattern_count, voice_count = score.rows, score.patterns, score.voices
    source_map: SourceMap | None = None
    if source is not None:
        compiled, source_map = compile_text_with_map(source)
        if compiled != data:
            raise ValueError("source does not compile to the supplied PM01 bytes")
    if source_map is None:
        voices = [f"v{index + 1}" for index in range(voice_count)]
        patterns = [f"p{index + 1}" for index in range(pattern_count)]
        pattern_lines: list[int | None] = [None] * pattern_count
        source_lines: dict[tuple[int, int], int] = {}
    else:
        voices = list(source_map.voices)
        patterns = list(source_map.patterns)
        pattern_lines = list(source_map.pattern_lines)
        source_lines = source_map.lines
    if source_map is None:
        instruments = [_patch_description(raw, f"i{index + 1}", None)
                       for index, raw in enumerate(score.patches)]
        instrument_names = [entry["name"] for entry in instruments]
    else:
        instruments = [_patch_description(
            score.patches[index], item.name, item.line, item.step_lines,
        ) for index, item in enumerate(source_map.instruments)]
        instrument_names = [item.name for item in source_map.instruments]
    order = score.orders
    reachable: dict[int, int] = {}
    for order_index, (left, right) in enumerate(order):
        for pattern in {left, right}:
            reachable.setdefault(pattern, order_index)
    notes = []
    warnings = []
    for pattern in range(pattern_count):
        if pattern not in reachable:
            warnings.append(_warning(
                patterns[pattern], None, None, None, pattern_lines[pattern],
                "unreachable-pattern", f"pattern {patterns[pattern]!r} is never selected by play",
            ))
        for voice in range(voice_count):
            for row in range(rows):
                midi, wave, volume, probability = cell(score, pattern, voice, row)
                if midi in (0, 255):
                    continue
                row_number = row + 1
                line = source_lines.get((pattern, voice))
                bar = None if pattern not in reachable else (reachable[pattern] * rows + row) // 16 + 1
                entry = {
                    "pattern": patterns[pattern], "voice": voices[voice], "row": row_number,
                    "midi": midi, "probability": probability, "line": line,
                }
                if wave >= 128:
                    entry["instrument"] = instrument_names[wave - 128]
                notes.append(entry)
                if probability == 0:
                    warnings.append(_warning(
                        patterns[pattern], voices[voice], row_number, bar, line,
                        "zero-probability", "attack has zero probability and never sounds",
                    ))
                if volume == 0:
                    warnings.append(_warning(
                        patterns[pattern], voices[voice], row_number, bar, line,
                        "silent-attack", "attack uses a zero-volume voice",
                    ))
    effects_names = [fx[0] for fx in score.effects]
    return {
        "bpm": score.bpm, "rows": rows, "voices": voices, "patterns": patterns,
        "order": [list(pair) for pair in order], "sfx": effects_names,
        "notes": notes, "warnings": warnings, "instruments": instruments,
    }
