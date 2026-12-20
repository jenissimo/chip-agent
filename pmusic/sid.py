"""SID tracker front end. Compile only the current row to bus writes."""
from .compiler import compile_text_with_map, CELL
from .score import decode
from .timeline import timeline
from .tracker_fx import extract, compile_fx, Bend
from .chipstream import stream

CLOCK = {"pal": 985248401, "ntsc": 1022727273}
CONTROL = (64, 16, 32, 128)


def numbers(tokens, *limits):
    if len(tokens) != len(limits):
        raise ValueError(f"expected {len(limits)} register parameters")
    values = [int(v, 0) for v in tokens]
    if any(not 0 <= n <= limit for n, limit in zip(values, limits)):
        raise ValueError(f"expected unsigned parameters up to {limits}")
    return values


class Sid:
    def __init__(self, source):
        source, commands = extract(source)
        lines = source.splitlines()
        self.patches, self.filters = {}, {}
        self.model = None
        in_block = False
        for i, line in enumerate(lines):
            words = line.partition("//")[0].split()
            if not words:
                continue
            cmd, *args = words
            if in_block or cmd in ("pattern", "sfx", "instrument"):
                in_block = cmd != "end"
                continue
            try:
                if cmd == "chip":
                    if (self.model or len(args) != 3 or args[0] != "sid" or
                            args[1] not in ("6581", "8580") or args[2] not in CLOCK):
                        raise ValueError("expected one chip sid 6581|8580 pal|ntsc")
                    self.model, self.clock = int(args[1]), CLOCK[args[2]]
                elif cmd == "sid":
                    if not args or args[0] in self.patches:
                        raise ValueError("missing or duplicate SID patch")
                    self.patches[args[0]] = numbers(args[1:], 4095, 15, 15, 15, 15, 3)
                elif cmd == "filter":
                    row, fc, res, route, mode, vol = numbers(args, 4096, 2047, 15, 7, 15, 15)
                    if not row or row - 1 in self.filters:
                        raise ValueError("filter row must be unique and positive")
                    self.filters[row - 1] = [(21, fc & 7), (22, fc >> 3),
                                             (23, res * 16 + route), (24, mode * 16 + vol)]
                else:
                    continue
            except ValueError as exc:
                raise ValueError(f"line {i+1}: {exc}") from exc
            lines[i] = ""
        if not self.model:
            raise ValueError("expected chip sid 6581|8580 pal|ntsc")
        self.source = "\n".join(lines)
        self.data, mapping = compile_text_with_map(self.source)
        s = self.score = decode(self.data)
        self.names = mapping.voices
        if s.patches or s.voices > 3:
            raise ValueError("SID supports three voices and sid patches instead of instrument tables")
        unknown = self.patches.keys() - set(self.names) - {e[0] for e in s.effects}
        if unknown:
            raise ValueError(f"unknown SID instruments {sorted(unknown)}")
        if any(row >= len(s.orders) * s.rows for row in self.filters):
            raise ValueError("filter row outside play order")
        self.pitch = [round(440 * 2 ** ((n-69)/12) * 2**24 * 1000 / self.clock) for n in range(128)]
        for cells in [s.cells, *(fx[4] for fx in s.effects)]:
            for note, *_ in CELL.iter_unpack(cells):
                if note != 255 and self.pitch[note] > 65535:
                    raise ValueError(f"MIDI {note} exceeds SID frequency range")
        self.fx = compile_fx(self, mapping, commands)


    def plan(self, rate, seed, events, mask=511):
        controls = [0] * 3
        def attack(v, name, note, wave, vol):
            base = v * 7
            if isinstance(note, Bend):
                f = min(65535, round(440 * 2 ** ((note-69)/12) * 2**24 * 1000 / self.clock))
                return [(base, f & 255), (base+1, f >> 8)]
            out = [(base + 4, controls[v])]
            if note in (0, 255) or not vol:
                return out
            pw, a, d, sustain, r, flags = self.patches.get(name, (1536, 1, 5, 10, 4, 0))
            f = min(65535, self.pitch[note])
            controls[v] = CONTROL[wave] | flags << 1
            out.extend([(base, f & 255), (base+1, f >> 8), (base+2, pw & 255), (base+3, pw >> 8),
                        (base+5, a*16 + d), (base+6, round(sustain*vol/100)*16 + r),
                        (base+4, controls[v] | 1)])
            return out

        yield 0, [(24, 15)]
        stolen = False
        length = len(self.score.orders) * self.score.rows
        for at, index, notes in timeline(self, rate, seed, events):
            if index is None:
                if notes is None:
                    stolen = False
                    yield at, [(18, controls[2])]
                else:
                    name, note, wave, vol = notes
                    if note or not stolen:
                        yield at, attack(2, name, note, wave, vol if mask & 256 else 0)
                    stolen = True
                continue
            writes = self.filters.get(index % length, []).copy() if index >= 0 else []
            for v, note, wave, vol in notes:
                if v == 2 and stolen:
                    continue
                writes.extend(attack(v, self.names[v], note, wave, 0 if v == 2 and not mask & 4 else vol))
            yield at, writes

    def metadata(self):
        return dict(model=self.model, clock_millihz=self.clock, patches=self.patches,
                    filter_rows=[i+1 for i in self.filters])

    def chunks(self, rate, seed, events, mask, frames, block=1024):
        mute = (~mask & 3) | (0 if mask & 260 else 4)
        return stream(self.plan(rate, seed, events, mask), rate, self.clock, self.model, mute, frames, block)
