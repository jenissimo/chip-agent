"""Compiler for the compact PM01 music and SFX interchange format.

The source language deliberately remains small enough to author in a prompt or
plain-text editor.  PM01 is the runtime contract shared with ``native/pm.c``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re
import struct
from typing import Sequence


MAGIC = b"PM01"
MAGIC_PATCHES = b"PM02"
HEADER = struct.Struct("<4sH6B")
CELL = struct.Struct("<BBBB")
MAX_PATTERNS = 32
MAX_SFX = 32
MAX_VOICES = 8
MAX_ROWS = 64
MAX_ORDER = 64
MAX_PATCHES = 32
MAX_PATCH_STEPS = 64
MAX_PM02_BYTES = 82_796

WAVES = {"pulse": 0, "pulse50": 0, "triangle": 1, "saw": 2, "noise": 3}
NOTE_RE = re.compile(r"^([A-G])([#b]?)(-?\d)(?:\?(\d{1,3}))?$")
PITCH = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


@dataclass(frozen=True)
class Voice:
    name: str
    wave: int
    volume: int


@dataclass(frozen=True)
class Instrument:
    name: str
    tick_ms: int
    steps: tuple[tuple[int, int, int, int], ...]
    loop: int | None
    release: int | None
    line: int
    step_lines: tuple[int, ...]


@dataclass
class Pattern:
    name: str
    cells: dict[str, list[tuple[int, int]]] = field(default_factory=dict)
    line: int = 0
    cell_lines: dict[str, int] = field(default_factory=dict)


@dataclass
class SoundEffect:
    name: str
    wave: int
    volume: int
    priority: int
    step_ms: int
    notes: list[tuple[int, int]] = field(default_factory=list)


@dataclass
class InstrumentDraft:
    name: str
    tick_ms: int
    line: int
    steps: list[tuple[int, int, int, int]] = field(default_factory=list)
    step_lines: list[int] = field(default_factory=list)
    loop: int | None = None
    release: int | None = None


@dataclass(frozen=True)
class SourceMap:
    """Authoring metadata kept out of the compact PM01 artifact."""

    voices: tuple[str, ...]
    patterns: tuple[str, ...]
    pattern_lines: tuple[int, ...]
    lines: dict[tuple[int, int], int]
    instruments: tuple[Instrument, ...]


def _error(line: int, message: str) -> ValueError:
    return ValueError(f"line {line}: {message}")


def _number(value: str, lower: int, upper: int, line: int, label: str) -> int:
    try:
        result = int(value, 10)
    except ValueError as exc:
        raise _error(line, f"{label} must be an integer") from exc
    if not lower <= result <= upper:
        raise _error(line, f"{label} must be {lower}..{upper}")
    return result


def _wave(value: str, line: int) -> int:
    wave = WAVES.get(value.lower())
    if wave is None:
        raise _error(line, f"unknown wave {value!r}")
    return wave


def _source_wave(value: str, instruments: dict[str, Instrument], line: int) -> int:
    """Return a PM01 oscillator or PM02 patch reference for a voice/SFX."""
    if value.startswith("@"):
        name = value[1:]
        if not name:
            raise _error(line, "instrument name is missing after @")
        try:
            return 128 + list(instruments).index(name)
        except ValueError as exc:
            raise _error(line, f"instrument {name!r} must be declared before use") from exc
    return _wave(value, line)


def _finish_instrument(draft: InstrumentDraft, line: int) -> Instrument:
    if not draft.steps:
        raise _error(draft.line, f"instrument {draft.name!r} has no steps")
    count = len(draft.steps)
    if draft.loop is not None and not 0 <= draft.loop < count:
        raise _error(line, "loop must name an existing step")
    if draft.release is not None:
        if not 0 < draft.release < count:
            raise _error(line, "release must name a non-first existing step")
        if draft.loop is not None and draft.loop >= draft.release:
            raise _error(line, "loop must precede release")
    return Instrument(draft.name, draft.tick_ms, tuple(draft.steps), draft.loop,
                      draft.release, draft.line, tuple(draft.step_lines))


def _patch_bytes(instrument: Instrument) -> bytes:
    """Serialize the versioned PM02 patch record with 0-based loop indices."""
    data = bytearray((instrument.tick_ms, len(instrument.steps),
                      255 if instrument.loop is None else instrument.loop,
                      255 if instrument.release is None else instrument.release))
    for ticks, wave, transpose, level in instrument.steps:
        data += bytes((ticks, wave, transpose & 255, level))
    return bytes(data)


def _note(token: str, line: int) -> tuple[int, int]:
    """Parse a tracker cell into MIDI note / probability.

    Zero is a sustain cell.  255 is note-off.  The optional ``?`` suffix is
    emitted unchanged so selection remains deterministic inside the runtime.
    """
    if token == ".":
        return 0, 100
    if token == "-":
        return 255, 100
    match = NOTE_RE.fullmatch(token)
    if match is None:
        raise _error(line, f"invalid cell {token!r}")
    letter, accidental, octave_text, probability_text = match.groups()
    midi = (int(octave_text) + 1) * 12 + PITCH[letter]
    midi += 1 if accidental == "#" else -1 if accidental == "b" else 0
    if not 1 <= midi <= 127:
        raise _error(line, f"note {token!r} is outside MIDI 1..127")
    probability = 100 if probability_text is None else _number(
        probability_text, 0, 100, line, "probability"
    )
    return midi, probability


def _cells(notes: Sequence[tuple[int, int]], rows: int, wave: int, volume: int) -> bytes:
    data = bytearray()
    for row in range(rows):
        note, probability = notes[row] if row < len(notes) else (0, 100)
        if note in (0, 255):
            data += CELL.pack(note, 0, 0, 100)
        else:
            data += CELL.pack(note, wave, volume, probability)
    return bytes(data)


def _compile(text: str, collect_positions: bool) -> tuple[bytes, SourceMap | None]:
    """Compile PM01 source, optionally retaining authoring-only source positions."""
    bpm = 120
    rows = 16
    voices: list[Voice] = []
    voice_names: set[str] = set()
    instruments: dict[str, Instrument] = {}
    patterns: list[Pattern] = []
    pattern_index: dict[str, int] = {}
    effects: list[SoundEffect] = []
    orders: list[tuple[str, str, int]] = []
    current: Pattern | SoundEffect | InstrumentDraft | None = None
    current_line = 0

    for line_number, raw_line in enumerate(text.splitlines(), 1):
        source = raw_line.split("//", 1)[0].strip()
        if not source:
            continue
        words = source.split()
        command = words[0].lower()

        if current is not None:
            if command == "end":
                if len(words) != 1:
                    raise _error(line_number, "end takes no arguments")
                if isinstance(current, SoundEffect) and not current.notes:
                    raise _error(current_line, f"SFX {current.name!r} has no cells")
                if isinstance(current, InstrumentDraft):
                    instruments[current.name] = _finish_instrument(current, line_number)
                current = None
                continue
            if isinstance(current, Pattern):
                voice_name = words[0].removesuffix(":")
                if voice_name not in voice_names:
                    raise _error(line_number, f"unknown voice {voice_name!r} in pattern")
                if voice_name in current.cells:
                    raise _error(line_number, f"voice {voice_name!r} appears twice in pattern")
                notes = [_note(token, line_number) for token in words[1:]]
                if not notes:
                    raise _error(line_number, "pattern voice needs at least one cell")
                if len(notes) > rows:
                    raise _error(line_number, f"pattern has {len(notes)} cells, rows is {rows}")
                current.cells[voice_name] = notes
                current.cell_lines[voice_name] = line_number
            elif isinstance(current, SoundEffect):
                if command in {"tempo", "rows", "voice", "pattern", "play", "sfx"}:
                    raise _error(line_number, "expected SFX cells or end")
                notes = [_note(token, line_number) for token in words]
                if len(current.notes) + len(notes) > MAX_ROWS:
                    raise _error(line_number, f"SFX has more than {MAX_ROWS} cells")
                current.notes.extend(notes)
            else:
                if command == "step":
                    if len(words) != 5:
                        raise _error(line_number, "step syntax is: step 2 triangle 12 100")
                    if len(current.steps) >= MAX_PATCH_STEPS:
                        raise _error(line_number, f"instrument has at most {MAX_PATCH_STEPS} steps")
                    current.steps.append((
                        _number(words[1], 1, 255, line_number, "step ticks"),
                        _wave(words[2], line_number),
                        _number(words[3], -96, 96, line_number, "transpose"),
                        _number(words[4], 0, 100, line_number, "step level"),
                    ))
                    current.step_lines.append(line_number)
                elif command in {"loop", "release"}:
                    if len(words) != 2:
                        raise _error(line_number, f"{command} syntax is: {command} 2")
                    if getattr(current, command) is not None:
                        raise _error(line_number, f"{command} appears twice")
                    # Text indices are 1-based, bytes are 0-based.
                    setattr(current, command, _number(words[1], 1, MAX_PATCH_STEPS,
                                                       line_number, command) - 1)
                else:
                    raise _error(line_number, "expected instrument step, loop, release or end")
            continue

        if command == "tempo":
            if len(words) != 2:
                raise _error(line_number, "tempo syntax is: tempo 120")
            bpm = _number(words[1], 30, 300, line_number, "tempo")
        elif command == "rows":
            if len(words) != 2:
                raise _error(line_number, "rows syntax is: rows 16")
            if patterns:
                raise _error(line_number, "rows must be declared before the first pattern")
            rows = _number(words[1], 1, MAX_ROWS, line_number, "rows")
        elif command == "instrument":
            if len(words) != 3:
                raise _error(line_number, "instrument syntax is: instrument pluck 10")
            if voices or patterns or effects:
                raise _error(line_number, "instrument must be declared before voices, patterns and SFX")
            name = words[1]
            if not name.isidentifier() or name in instruments:
                raise _error(line_number, f"invalid or duplicate instrument {name!r}")
            if len(instruments) >= MAX_PATCHES:
                raise _error(line_number, f"at most {MAX_PATCHES} instruments")
            current = InstrumentDraft(name, _number(words[2], 1, 255, line_number, "tick ms"), line_number)
            current_line = line_number
        elif command == "voice":
            if len(words) != 4:
                raise _error(line_number, "voice syntax is: voice lead triangle 80")
            name = words[1]
            if name in voice_names:
                raise _error(line_number, f"duplicate voice {name!r}")
            if len(voices) >= MAX_VOICES:
                raise _error(line_number, f"at most {MAX_VOICES} voices")
            voices.append(Voice(name, _source_wave(words[2], instruments, line_number),
                                _number(words[3], 0, 100, line_number, "volume")))
            voice_names.add(name)
        elif command == "pattern":
            if len(words) != 2:
                raise _error(line_number, "pattern syntax is: pattern A")
            name = words[1]
            if name in pattern_index:
                raise _error(line_number, f"duplicate pattern {name!r}")
            if len(patterns) >= MAX_PATTERNS:
                raise _error(line_number, f"at most {MAX_PATTERNS} patterns")
            current = Pattern(name, line=line_number)
            current_line = line_number
            patterns.append(current)
            pattern_index[name] = len(patterns) - 1
        elif command == "play":
            if len(words) < 2:
                raise _error(line_number, "play needs one or more patterns")
            for spec in words[1:]:
                pair = spec.split("|")
                if len(pair) > 2 or not pair[0] or (len(pair) == 2 and not pair[1]):
                    raise _error(line_number, f"invalid play entry {spec!r}")
                orders.append((pair[0], pair[-1], line_number))
            if len(orders) > MAX_ORDER:
                raise _error(line_number, f"at most {MAX_ORDER} play entries")
        elif command == "sfx":
            if len(words) != 6:
                raise _error(line_number, "sfx syntax is: sfx coin pulse 80 5 40")
            name = words[1]
            try:
                name_bytes = name.encode("ascii", "strict")
            except UnicodeEncodeError as exc:
                raise _error(line_number, "SFX id must use ASCII") from exc
            if not name.isprintable() or b"@" in name_bytes or len(name_bytes) > 15:
                raise _error(line_number, "SFX id must be at most 15 ASCII bytes")
            if any(effect.name == name for effect in effects):
                raise _error(line_number, f"duplicate SFX {name!r}")
            if len(effects) >= MAX_SFX:
                raise _error(line_number, f"at most {MAX_SFX} effects")
            current = SoundEffect(
                name, _source_wave(words[2], instruments, line_number), _number(words[3], 0, 100, line_number, "volume"),
                _number(words[4], 0, 255, line_number, "priority"),
                _number(words[5], 1, 255, line_number, "step_ms"),
            )
            current_line = line_number
            effects.append(current)
        else:
            raise _error(line_number, f"unknown command {words[0]!r}")

    if current is not None:
        kind = "pattern" if isinstance(current, Pattern) else "SFX" if isinstance(current, SoundEffect) else "instrument"
        raise _error(current_line, f"missing end for {kind}")
    if not patterns and not effects:
        raise ValueError("line 1: song has no patterns or SFX")
    if patterns and not voices:
        raise ValueError("line 1: music requires at least one voice")
    if not voices:
        # An SFX-only artifact has the smallest valid silent music program.
        voices.append(Voice("_silent", 0, 0))
        rows = 1
    if not patterns:
        # An SFX-only artifact must remain a valid music program.
        patterns.append(Pattern("_silent"))
        pattern_index["_silent"] = 0
    if not orders:
        orders.append((patterns[0].name, patterns[0].name, 1))

    magic = MAGIC_PATCHES if instruments else MAGIC
    output = bytearray(HEADER.pack(magic, bpm, rows, len(patterns), len(effects), len(voices), len(orders),
                                   len(instruments)))
    for left, right, line in orders:
        if left not in pattern_index or right not in pattern_index:
            raise _error(line, f"play references an unknown pattern {left if left not in pattern_index else right!r}")
        output += bytes((pattern_index[left], pattern_index[right]))
    for pattern in patterns:
        for voice in voices:
            output += _cells(pattern.cells.get(voice.name, ()), rows, voice.wave, voice.volume)
    for effect in effects:
        name = effect.name.encode("ascii")
        output += name + b"\0" * (16 - len(name))
        output += bytes((effect.priority, effect.step_ms, len(effect.notes)))
        output += _cells(effect.notes, len(effect.notes), effect.wave, effect.volume)
    for instrument in instruments.values():
        output += _patch_bytes(instrument)
    if len(output) > MAX_PM02_BYTES:
        raise ValueError(f"compiled PM02 is {len(output)} bytes, maximum is {MAX_PM02_BYTES}")
    if not collect_positions:
        return bytes(output), None
    return bytes(output), SourceMap(
        tuple(voice.name for voice in voices),
        tuple(pattern.name for pattern in patterns),
        tuple(pattern.line for pattern in patterns),
        {(i, j): pattern.cell_lines[voice.name]
         for i, pattern in enumerate(patterns) for j, voice in enumerate(voices)
         if voice.name in pattern.cell_lines},
        tuple(instruments.values()),
    )


def compile_text(text: str) -> bytes:
    """Compile PM01 source. All authoring errors carry a one-based line."""
    return _compile(text, False)[0]


def compile_text_with_map(text: str) -> tuple[bytes, SourceMap]:
    """Compile PM01 and return diagnostics metadata without changing its bytes."""
    data, source_map = _compile(text, True)
    assert source_map is not None
    return data, source_map
