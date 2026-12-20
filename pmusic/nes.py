"""NTSC 2A03 tracker and a small inline DPCM bank."""
from .compiler import CELL, compile_text_with_map
from .score import decode
from .timeline import timeline
from .tracker_fx import extract, compile_fx, Bend, Retrigger

LANES = ("pulse1", "pulse2", "triangle", "noise", "dmc")


class Nes:
    model = 203
    clock = 1789773000

    def __init__(self, source):
        source, commands = extract(source)
        lines = source.splitlines()
        self.patches = {}
        self.memory = None
        bank = bytearray()
        header = inside = False
        for i, line in enumerate(lines):
            parts = line.partition("//")[0].split()
            if not parts:
                continue
            cmd, *args = parts
            if inside or cmd in ("sfx", "pattern", "instrument"):
                inside = cmd != "end"
                continue
            try:
                if cmd == "chip":
                    if header or args != ["nes", "ntsc"]:
                        raise ValueError("expected one chip nes ntsc")
                    header = True
                elif cmd == "apu":
                    if len(args) not in (2, 3) or args[1] not in LANES[:4]:
                        raise ValueError("expected apu NAME pulse1|pulse2|triangle|noise [setting]")
                    name, lane, *setting = args
                    channel = LANES.index(lane)
                    value = int(setting[0]) if setting else (2 if channel < 2 else 0)
                    if not 0 <= value <= (3, 3, 0, 1)[channel]:
                        raise ValueError("pulse duty 0..3, noise mode 0..1, triangle 0")
                    self.add(name, (channel, value))
                elif cmd == "dpcm":
                    if len(args) != 3:
                        raise ValueError("expected dpcm NAME RATE HEX")
                    name, speed, hex_data = args
                    rate = int(speed)
                    data = bytes.fromhex(hex_data)
                    if not 0 <= rate <= 15 or len(data) % 16 != 1 or len(data) > 4081:
                        raise ValueError("DPCM rate 0..15, length 16*n+1 bytes up to 4081")
                    offset = (len(bank) + 63) & ~63
                    if offset + len(data) > 16384:
                        raise ValueError("DPCM bank exceeds $c000..$ffff")
                    bank.extend(bytes(offset-len(bank)))
                    bank.extend(data)
                    self.add(name, (4, rate, offset // 64, len(data) // 16))
                else:
                    continue
            except ValueError as exc:
                raise ValueError(f"line {i+1}: {exc}") from exc
            lines[i] = ""
        if not header:
            raise ValueError("expected chip nes ntsc")
        if bank:
            self.memory = bytes(0x4000) + bank
        self.source = "\n".join(lines)
        self.data, mapping = compile_text_with_map(self.source)
        self.score = decode(self.data)
        self.names = mapping.voices
        if self.score.patches:
            raise ValueError("use apu and dpcm for NES instruments")
        expected = set(self.names) | {fx[0] for fx in self.score.effects}
        if expected != self.patches.keys():
            raise ValueError(f"unmatched NES instruments {sorted(expected ^ self.patches.keys())}")
        if len({self.patches[n][0] for n in self.names}) != len(self.names):
            raise ValueError("two voices cannot share one NES channel")
        for index, name in enumerate(self.names):
            for pattern in range(self.score.patterns):
                start = (pattern * self.score.voices + index) * self.score.rows * 4
                self.validate(name, self.score.cells[start:start + 4*self.score.rows])
        for name, _, _, _, cells in self.score.effects:
            self.validate(name, cells)
        self.fx = compile_fx(self, mapping, commands)


    def add(self, name, patch):
        if name in self.patches:
            raise ValueError(f"duplicate NES instrument {name}")
        self.patches[name] = patch

    def validate(self, name, data):
        lane = self.patches[name][0]
        for note, *_ in CELL.iter_unpack(data):
            if lane < 3 and 0 < note < 255:
                self.period(lane, note)

    @staticmethod
    def period(lane, note):
        hz = 440 * 2 ** ((note - 69)/12)
        t = round(1789773 / ((32 if lane == 2 else 16) * hz)) - 1
        if isinstance(note, (Bend, Retrigger)):
            return max(2 if lane == 2 else 8, min(t,2047))
        if not (2 if lane == 2 else 8) <= t <= 2047:
            raise ValueError(f"MIDI {note} outside {LANES[lane]} timer range")
        return t

    def metadata(self):
        return dict(model="2A03", clock_millihz=self.clock, patches=self.patches,
                    bank_bytes=len(self.memory)-16384 if self.memory else 0)

    def plan(self, rate, seed, events, mask=511):
        high = [None]*3
        def write(name, note, volume):
            channel, param, *sample = self.patches[name]
            if not note:
                return []
            if note == 255 or not volume:
                # Avoid rewriting $4015 during a sample. Clearing DMC stops
                # the reader and setting it again restarts a completed sample.
                if channel == 4:
                    return [(0x4015, 15)]
                if channel == 2:
                    return [(0x4008, 128)]
                return [(0x4000 + 4*channel, 0x30)]
            if channel == 4:
                return [(0x4015, 15), (0x4010, param), (0x4011, 0),
                        (0x4012, sample[0]), (0x4013, sample[1]), (0x4015, 31)]
            out = []
            if channel == 3:
                # Short hardware envelope. Higher notes select faster LFSR taps.
                out.extend([(0x400c, round(volume*15/100)), (0x400e, param*128 + 15-min(15, max(0, note-55))),
                            (0x400f, 0x18)])
            else:
                timer = self.period(channel, note)
                base = 0x4000 + channel*4
                old, high[channel] = high[channel], timer >> 8
                if isinstance(note, Bend):
                    # Writing the high register also resets the pulse sequencer.
                    out.append((base+2, timer & 255))
                    if high[channel] != old:
                        out.append((base+3, 8 | high[channel]))
                    return out
                if channel < 2:
                    out.extend([(base, param*64 + 48 + max(1, round(volume*15/100))),
                                (base+1, 0x09)])
                else:
                    out.append((base, 0xff))
                out.extend([(base+2, timer & 255), (base+3, 8 | (timer >> 8))])
            return out

        fx = None
        yield 0, [(0x4017, 0x40), (0x4015, 15)]
        for at, row, notes in timeline(self, rate, seed, events):
            out = []
            if row is None:
                if fx and (notes is None or notes[0] != fx):
                    out.extend(write(fx, 255, 0))
                fx = notes[0] if notes else None
                if fx:
                    out.extend(write(fx, notes[1], notes[3] if mask & 256 else 0))
            else:
                for v, note, _, vol in notes:
                    name = self.names[v]
                    if mask & (1 << v) and (not fx or self.patches[fx][0] != self.patches[name][0]):
                        out.extend(write(name, note, vol))
            yield at, out
