"""The small authoring layer used by ``.pma`` scores.

The layer deliberately emits plain PM source.  It has no runtime counterpart,
which keeps a generated score debuggable in the tracker and portable to every
existing PM target.
"""

from __future__ import annotations

from dataclasses import dataclass
import re


_MODES = {
    "major": (0, 2, 4, 5, 7, 9, 11),
    "minor": (0, 2, 3, 5, 7, 8, 10),
    "ionian": (0, 2, 4, 5, 7, 9, 11),
    "dorian": (0, 2, 3, 5, 7, 9, 10),
    "phrygian": (0, 1, 3, 5, 7, 8, 10),
    "lydian": (0, 2, 4, 6, 7, 9, 11),
    "mixolydian": (0, 2, 4, 5, 7, 9, 10),
    "aeolian": (0, 2, 3, 5, 7, 8, 10),
    "locrian": (0, 1, 3, 5, 6, 8, 10),
}
_LETTERS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
_NOTE = re.compile(r"^([A-G])([#b]?)(-?\d)$")
_DEGREE = re.compile(r"^([b#]?)([1-7])([+-]*)$")
_ROMAN = re.compile(r"^([b#]?)([ivIV]+)(7?)$")
_MAX_EVENTS = 4096


@dataclass(frozen=True)
class Degree:
    degree: int
    accidental: int
    octave: int
    duration: int


@dataclass(frozen=True)
class Reference:
    name: str
    transpose: int = 0
    invert: bool = False


@dataclass(frozen=True)
class Choice:
    names: tuple[str, ...]


@dataclass(frozen=True)
class Motif:
    line: int
    pieces: tuple[Degree | Reference | Choice, ...]


@dataclass(frozen=True)
class Compose:
    line: int
    end: int
    name: str
    lines: tuple[tuple[int, tuple[str, ...]], ...]
    root: int
    scale: tuple[int, ...]


class _Random:
    def __init__(self, seed: int):
        if not isinstance(seed, int) or not 0 <= seed < 2**32:
            raise ValueError("seed must be an unsigned 32-bit integer")
        self.value = seed or 0x6D2B79F5

    def pick(self, length: int) -> int:
        self.value ^= (self.value << 13) & 0xFFFFFFFF
        self.value ^= self.value >> 17
        self.value ^= (self.value << 5) & 0xFFFFFFFF
        return self.value % length


def _error(line: int, message: str) -> ValueError:
    return ValueError(f"line {line}: {message}")


def _integer(text: str, low: int, high: int, line: int, label: str) -> int:
    try:
        value = int(text)
    except ValueError as exc:
        raise _error(line, f"{label} must be an integer") from exc
    if not low <= value <= high:
        raise _error(line, f"{label} must be {low}..{high}")
    return value


def _midi(text: str, line: int) -> int:
    match = _NOTE.fullmatch(text)
    if match is None:
        raise _error(line, f"invalid note {text!r}")
    letter, accidental, octave = match.groups()
    value = (int(octave) + 1) * 12 + _LETTERS[letter]
    value += 1 if accidental == "#" else -1 if accidental == "b" else 0
    if not 1 <= value <= 127:
        raise _error(line, f"note {text!r} is outside MIDI 1..127")
    return value


def _degree(text: str, line: int, duration: int) -> Degree:
    match = _DEGREE.fullmatch(text)
    if match is None:
        raise _error(line, f"invalid scale degree {text!r}")
    accidental, degree, octaves = match.groups()
    return Degree(int(degree), {"b": -1, "#": 1}.get(accidental, 0),
                  octaves.count("+") - octaves.count("-"), duration)


def _parse_term(text: str, line: int) -> Degree:
    degree, separator, duration = text.partition(":")
    if not separator:
        raise _error(line, f"motif event {text!r} needs DEGREE:DURATION")
    return _degree(degree, line, _integer(duration, 1, 64, line, "duration"))


def _parse_options(words: tuple[str, ...], line: int) -> tuple[int, bool, int | None, int | None, int, int]:
    transpose = 0
    invert = False
    start = end = None
    stretch = shrink = 1
    index = 0
    while index < len(words):
        word = words[index]
        if word == "transpose" and index + 1 < len(words):
            transpose = _integer(words[index + 1], -48, 48, line, "transpose")
            index += 2
        elif word == "invert":
            invert = True
            index += 1
        elif word == "slice" and index + 2 < len(words):
            start = _integer(words[index + 1], 1, _MAX_EVENTS, line, "slice start")
            end = _integer(words[index + 2], start, _MAX_EVENTS, line, "slice end")
            index += 3
        elif word == "stretch" and index + 1 < len(words):
            stretch = _integer(words[index + 1], 1, 64, line, "stretch")
            index += 2
        elif word == "shrink" and index + 1 < len(words):
            shrink = _integer(words[index + 1], 1, 64, line, "shrink")
            index += 2
        else:
            raise _error(line, f"unknown phrase option {word!r}")
    return transpose, invert, start, end, stretch, shrink


def _tone(root: int, scale: tuple[int, ...], degree: int, accidental: int = 0, octave: int = 0) -> int:
    offset = degree - 1
    return root + scale[offset % 7] + 12 * (offset // 7 + octave) + accidental


def _format(midi: int) -> str:
    if not 1 <= midi <= 127:
        raise ValueError("composition generated a MIDI note outside 1..127")
    return f"{_NAMES[midi % 12]}{midi // 12 - 1}"


def _roman(symbol: str, line: int, root: int, scale: tuple[int, ...]) -> tuple[int, ...]:
    match = _ROMAN.fullmatch(symbol)
    if match is None:
        raise _error(line, f"invalid chord {symbol!r}")
    accidental, roman, seventh = match.groups()
    try:
        number = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7}[roman.upper()]
    except KeyError as exc:
        raise _error(line, f"invalid chord {symbol!r}") from exc
    alter = {"b": -1, "#": 1}.get(accidental, 0)
    size = 4 if seventh else 3
    return tuple(_tone(root, scale, number + 2 * item, alter) for item in range(size))


def _voicing(tones, low, high, line, arpeggio):
    # One best path per possible octave. Anchor the first note at midrange.
    costs = {(low + high) // 2: 0}
    back = []
    for tone in tones:
        choices = range(low + (tone-low) % 12, high+1, 12)
        if not choices:
            raise _error(line, "chord inversion has no note inside its range")
        paths = {n: min((cost + abs(n-prev), prev) for prev, cost in costs.items()) for n in choices}
        if not back or arpeggio:
            n = min(paths, key=lambda k: (paths[k][0], k))
            paths = {n: paths[n]}
        costs = {n: pair[0] for n, pair in paths.items()}
        back.append(paths)
    note = min(costs, key=lambda k: (costs[k], k))
    result = []
    for paths in reversed(back):
        result.append(note)
        note = paths[note][1]
    return reversed(result)


def _motif_events(name: str, motifs: dict[str, Motif], random: _Random, line: int,
                  stack: tuple[str, ...] = ()) -> list[Degree]:
    if len(stack) >= 64:
        raise _error(line, "motif nesting exceeds 64")
    if name in stack:
        raise _error(line, "motif cycle: " + " -> ".join((*stack, name)))
    if name not in motifs:
        raise _error(line, f"unknown motif {name!r}")
    output: list[Degree] = []
    for piece in motifs[name].pieces:
        if isinstance(piece, Degree):
            output.append(piece)
        elif isinstance(piece, Choice):
            output.extend(_motif_events(piece.names[random.pick(len(piece.names))], motifs, random, line, (*stack, name)))
        else:
            for value in _motif_events(piece.name, motifs, random, line, (*stack, name)):
                degree = 2 - value.degree if piece.invert else value.degree
                accidental = -value.accidental if piece.invert else value.accidental
                output.append(Degree(degree, accidental + piece.transpose,
                                     -value.octave if piece.invert else value.octave, value.duration))
        if len(output) > _MAX_EVENTS:
            raise _error(line, f"motif expansion exceeds {_MAX_EVENTS} events")
    return output


def _events_to_cells(events: list[tuple[int, int]], rows: int, line: int) -> list[str]:
    cells = ["."] * rows
    cursor = 0
    for midi, duration in events:
        if cursor + duration > rows:
            raise _error(line, f"composition occupies more than {rows} rows")
        if not 1 <= midi <= 127:
            raise _error(line, f"MIDI note {midi} outside 1..127")
        cells[cursor] = _format(midi)
        cursor += duration
    if cursor < rows and cursor:
        cells[cursor] = "-"
    return cells


def _phrase(words: tuple[str, ...], motifs: dict[str, Motif], random: _Random,
            root: int, scale: tuple[int, ...], rows: int, line: int) -> list[str]:
    if len(words) < 2 or words[0] != "motif":
        raise _error(line, "phrase syntax is: line voice motif NAME [options]")
    name = words[1]
    options = list(words[2:])
    if "variant" in options:
        index = options.index("variant")
        alternatives = options[index + 1:]
        if not alternatives:
            raise _error(line, "variant needs one or more motif names")
        name = alternatives[random.pick(len(alternatives))]
        options = options[:index]
    events = _motif_events(name, motifs, random, line)
    transpose, invert, start, end, stretch, shrink = _parse_options(tuple(options), line)
    if start is not None:
        if end > len(events):
            raise _error(line, "slice exceeds motif length")
        events = events[start - 1:end]
    output = []
    for event in events:
        degree = 2 - event.degree if invert else event.degree
        accidental = -event.accidental if invert else event.accidental
        duration = event.duration * stretch
        if duration % shrink:
            raise _error(line, "shrink must divide every selected duration")
        output.append((_tone(root, scale, degree, accidental, -event.octave if invert else event.octave) + transpose, duration // shrink))
    return _events_to_cells(output, rows, line)


def _harmony(words: tuple[str, ...], root: int, scale: tuple[int, ...], rows: int,
             line: int, arpeggio: bool) -> list[str]:
    try:
        marker = words.index("inversion")
        symbols = words[:marker]
        inversion = _integer(words[marker + 1], 0, 3, line, "inversion")
        if words[marker + 2] != "range":
            raise ValueError
        low = _midi(words[marker + 3], line)
        high = _midi(words[marker + 4], line)
        if low > high:
            raise _error(line, "range is descending")
        tail = words[marker + 5:]
        step = 1
        if arpeggio:
            if len(tail) < 2 or tail[0] != "step":
                raise ValueError
            step = _integer(tail[1], 1, 4, line, "arpeggio step")
            tail = tail[2:]
        if len(tail) != 2 or tail[0] != "duration":
            raise ValueError
        duration = _integer(tail[1], 1, 64, line, "duration")
    except (ValueError, IndexError):
        form = "arp" if arpeggio else "chord"
        raise _error(line, f"{form} needs SYMBOL... inversion N range LOW HIGH" +
                     (" step N" if arpeggio else "") + " duration N") from None
    if len(symbols) > rows:
        raise _error(line, "too many chords for one pattern")
    if not symbols:
        raise _error(line, "harmony needs at least one chord")
    tones = []
    for symbol in symbols:
        notes = _roman(symbol, line, root, scale)
        start = inversion % len(notes)
        rotation = notes[start:] + notes[:start]
        tones.extend(rotation[::step] if arpeggio else rotation[:1])
    output = [(n, duration) for n in _voicing(tones, low, high, line, arpeggio)]
    return _events_to_cells(output, rows, line)


def expand(source: str, seed: int = 1) -> str:
    """Expand a `.pma` source to plain PM text.

    All authoring directives are removed as comments.  Original PM blocks stay
    byte-for-byte readable, and generated patterns are appended after them.
    """
    random = _Random(seed)
    lines = source.splitlines()
    output = list(lines)
    rows = 16
    root = 60
    scale = _MODES["major"]
    motifs: dict[str, Motif] = {}
    compositions: list[Compose] = []
    composition_names: set[str] = set()
    voices: set[str] = set()
    patterns: set[str] = set()
    inside: str | None = None
    composition_name = ""
    composition_line = 0
    composition_lines: list[tuple[int, tuple[str, ...]]] = []

    def erase(index: int) -> None:
        output[index] = f"// composition source line {index + 1}"

    for number, raw in enumerate(lines, 1):
        words = tuple(raw.split("//", 1)[0].split())
        if not words:
            continue
        command = words[0].lower()
        if inside == "composition":
            erase(number - 1)
            if command == "end":
                compositions.append(Compose(composition_line, number, composition_name,
                                            tuple(composition_lines), root, scale))
                inside = None
            elif command == "line" and len(words) >= 3:
                composition_lines.append((number, words[1:]))
            else:
                raise _error(number, "composition accepts line VOICE motif|chord|arp ... or end")
            continue
        if command == "pattern" and len(words) == 2:
            patterns.add(words[1])
        if command in {"pattern", "sfx", "instrument"}:
            inside = command
        elif command == "end" and inside:
            inside = None
        if inside:
            continue
        if command == "rows" and len(words) == 2:
            rows = _integer(words[1], 1, 64, number, "rows")
        elif command == "voice" and len(words) >= 2:
            voices.add(words[1])
        elif command == "key":
            if len(words) != 3 or words[2].lower() not in _MODES:
                raise _error(number, "key syntax is: key C4 major|minor|dorian|...")
            root = _midi(words[1], number)
            scale = _MODES[words[2].lower()]
            erase(number - 1)
        elif command == "motif":
            if len(words) < 3 or not words[1].isidentifier() or words[1] in motifs:
                raise _error(number, "motif needs a unique name and material")
            if words[2] == "choose":
                if len(words) < 5:
                    raise _error(number, "motif choose needs two or more motif names")
                pieces: tuple[Degree | Reference | Choice, ...] = (Choice(words[3:]),)
            elif words[2] == "use":
                if len(words) < 4:
                    raise _error(number, "motif use needs another motif name")
                transpose, invert, start, end, stretch, shrink = _parse_options(words[4:], number)
                if start is not None or stretch != 1 or shrink != 1:
                    raise _error(number, "motif use permits only transpose and invert")
                pieces = (Reference(words[3], transpose, invert),)
            else:
                pieces = tuple(_parse_term(value, number) for value in words[2:])
            motifs[words[1]] = Motif(number, pieces)
            erase(number - 1)
        elif command == "composition":
            if (len(words) != 2 or not words[1].isidentifier() or words[1] in patterns or
                    words[1] in composition_names):
                raise _error(number, "composition needs a new pattern name")
            composition_name = words[1]
            composition_names.add(composition_name)
            composition_line = number
            composition_lines = []
            inside = "composition"
            erase(number - 1)

    if inside == "composition":
        raise _error(composition_line, "composition is missing end")
    for composition in compositions:
        if composition.name in patterns:
            raise _error(composition.line, f"duplicate pattern {composition.name!r}")
        cells: dict[str, list[str]] = {}
        for line, words in composition.lines:
            voice, kind, *rest = words
            if voice not in voices:
                raise _error(line, f"unknown voice {voice!r}")
            if voice in cells:
                raise _error(line, f"voice {voice!r} appears twice in composition")
            if kind == "off" and not rest:
                cells[voice] = ["-"] + ["."] * (rows-1)
            elif kind == "motif" and rest:
                cells[voice] = _phrase((kind, *rest), motifs, random, composition.root,
                                       composition.scale, rows, line)
            elif kind == "chord":
                cells[voice] = _harmony(tuple(rest), composition.root, composition.scale,
                                        rows, line, False)
            elif kind in {"arp", "arpeggio"}:
                cells[voice] = _harmony(tuple(rest), composition.root, composition.scale,
                                        rows, line, True)
            else:
                raise _error(line, "line needs motif, chord, arp or off")
        output[composition.line - 1] = f"pattern {composition.name} // generated from composition source line {composition.line}"
        for line, words in composition.lines:
            voice = words[0]
            output[line - 1] = f"{voice} {' '.join(cells[voice])} // composition source line {line}"
        output[composition.end - 1] = "end"
        patterns.add(composition.name)
    return "\n".join(output) + "\n"
