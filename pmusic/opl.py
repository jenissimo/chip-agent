"""Tracker lowering for optional OPL2 and OPL3 backends."""

from __future__ import annotations
from math import log10

from dataclasses import dataclass

from .compiler import compile_text_with_map
from .score import decode
from .timeline import timeline
from .tracker_fx import extract, compile_fx, Bend, Retrigger

OP_OFFSET = (
    (0, 3),
    (1, 4),
    (2, 5),
    (8, 11),
    (9, 12),
    (10, 13),
    (16, 19),
    (17, 20),
    (18, 21),
)
PAIR = {0: 0, 1: 1, 2: 2, 9: 3, 10: 4, 11: 5}
CLOCK = {3812: 3579545000, 262: 14318180000}


@dataclass(frozen=True)
class Operator:
    mul: int
    tl: int
    ar: int
    dr: int
    sl: int
    rr: int
    wave: int


@dataclass(frozen=True)
class Patch:
    count: int
    feedback: int
    pan: int
    ops: tuple[Operator, ...]


def number(text, low, high, title):
    try:
        value = int(text, 0)
    except ValueError as error:
        raise ValueError(f"{title} must be an integer") from error
    if not low <= value <= high:
        raise ValueError(f"{title} must be {low}..{high}")
    return value


def pan(value, opl3):
    result = {"l": 16, "r": 32, "lr": 48}.get(value.lower())
    if result is None or (not opl3 and result != 48):
        raise ValueError("pan must be lr for OPL2 or l, r, lr for OPL3")
    return result


def channel(value, model):
    if not value.lower().startswith("ch"):
        raise ValueError("route must be ch1..ch9 or ch1..ch18")
    return number(value[2:], 1, 18 if model == 262 else 9, "channel") - 1


def reg(ch, base):
    return base + ch % 9 + (256 if ch >= 9 else 0)


def opreg(ch, side, base):
    return base + OP_OFFSET[ch % 9][side] + (256 if ch >= 9 else 0)


def default(wave):
    return Patch(
        2,
        3,
        48,
        (
            Operator(2 if wave == 2 else 1, 45, 12, 8, 6, 6, wave & 7),
            Operator(1, 8, 14, 6, 5, 6, wave & 7),
        ),
    )


class Opl:
    def __init__(self, text):
        text, commands = extract(text)
        self.model = None
        self.routes = {}
        self.sfx_routes = {}
        self.patches = {}
        self.raw = {}
        pending = {}
        plain = []
        block = None
        for line, original in enumerate(text.splitlines(), 1):
            words = original.partition("//")[0].split()
            if not words:
                plain.append(original)
                continue
            cmd, *args = words
            cmd = cmd.lower()
            if block:
                plain.append(original)
                if cmd == "end":
                    block = None
                continue
            if cmd in {"pattern", "sfx", "instrument"}:
                plain.append(original)
                block = cmd
                continue
            try:
                if cmd == "chip":
                    if (
                        self.model is not None
                        or len(args) != 1
                        or args[0].lower() not in {"opl2", "opl3"}
                    ):
                        raise ValueError("expected one chip opl2 or opl3")
                    self.model = 3812 if args[0].lower() == "opl2" else 262
                elif cmd in {"route", "sfxroute"}:
                    target = self.routes if cmd == "route" else self.sfx_routes
                    if (
                        self.model is None
                        or len(args) != 2
                        or not args[0].isidentifier()
                        or args[0] in target
                    ):
                        raise ValueError(f"{cmd} syntax is: {cmd} lead ch1")
                    target[args[0]] = channel(args[1], self.model)
                elif cmd == "opl":
                    if self.model is None or len(args) != 4 or args[0] in self.patches:
                        raise ValueError("opl syntax is: opl lead 2 3 lr")
                    count = number(args[1], 2, 4, "operator count")
                    if count == 4 and self.model != 262:
                        raise ValueError("four-operator patches require OPL3")
                    self.patches[args[0]] = Patch(
                        count,
                        number(args[2], 0, 7, "feedback"),
                        pan(args[3], self.model == 262),
                        (),
                    )
                    pending[args[0]] = {}
                elif cmd == "op":
                    if len(args) != 9 or args[0] not in self.patches:
                        raise ValueError(
                            "op needs a preceding opl and: op lead 1 1 24 15 6 5 0"
                        )
                    i = number(args[1], 1, self.patches[args[0]].count, "operator")
                    if i in pending[args[0]]:
                        raise ValueError("operator appears twice")
                    pending[args[0]][i] = Operator(
                        *(
                            number(v, *limits, title)
                            for v, limits, title in zip(
                                args[2:],
                                (
                                    (0, 15),
                                    (0, 63),
                                    (0, 15),
                                    (0, 15),
                                    (0, 15),
                                    (0, 15),
                                    (0, 7),
                                ),
                                (
                                    "multiply",
                                    "total level",
                                    "attack",
                                    "decay",
                                    "sustain",
                                    "release",
                                    "waveform",
                                ),
                            )
                        )
                    )
                elif cmd == "raw":
                    if len(args) != 3:
                        raise ValueError("raw syntax is: raw 1 0x105 1")
                    row = number(args[0], 1, 4096, "raw row") - 1
                    address = number(
                        args[1], 0, 511 if self.model == 262 else 255, "raw address"
                    )
                    self.raw.setdefault(row, []).append(
                        (address, number(args[2], 0, 255, "raw value"))
                    )
                else:
                    plain.append(original)
                    continue
                plain.append("")
            except ValueError as error:
                raise ValueError(f"line {line}: {error}") from error
        if self.model is None:
            raise ValueError("expected chip opl2 or opl3")
        for name, patch in tuple(self.patches.items()):
            if len(pending[name]) != patch.count:
                raise ValueError(f"OPL patch {name!r} needs {patch.count} operators")
            self.patches[name] = Patch(
                patch.count,
                patch.feedback,
                patch.pan,
                tuple(pending[name][i] for i in range(1, patch.count + 1)),
            )
        self.clock = CLOCK[self.model]
        self.source = "\n".join(plain)
        self.data, self.source_map = compile_text_with_map(self.source)
        self.score = decode(self.data)
        self.names = self.source_map.voices
        if self.score.patches:
            raise ValueError("OPL uses opl/op patches, not PM02 instrument tables")
        names = set(self.names)
        effects = {x[0] for x in self.score.effects}
        if names - self.routes.keys():
            raise ValueError(
                f"voice {sorted(names-self.routes.keys())[0]!r} has no route"
            )
        if self.routes.keys() - names:
            raise ValueError(f"unknown route voice {sorted(self.routes.keys()-names)}")
        if effects - self.sfx_routes.keys():
            raise ValueError(
                f"SFX {sorted(effects-self.sfx_routes.keys())[0]!r} has no route"
            )
        if self.sfx_routes.keys() - effects:
            raise ValueError(
                f"unknown SFX route {sorted(self.sfx_routes.keys()-effects)}"
            )
        used = [*self.routes.values(), *self.sfx_routes.values()]
        if len(set(used)) != len(used):
            raise ValueError("all music and SFX routes must be unique")
        if self.patches.keys() - names - effects:
            raise ValueError(
                f"unknown OPL patch {sorted(self.patches.keys()-names-effects)}"
            )
        for name, patch in self.patches.items():
            ch = self.routes.get(name, self.sfx_routes.get(name))
            if patch.count == 4 and (ch not in PAIR or ch + 3 in used):
                raise ValueError(
                    f"four-operator patch {name!r} needs free channel 1, 2, 3, 10, 11 or 12"
                )
        if any(row >= len(self.score.orders) * self.score.rows for row in self.raw):
            raise ValueError("raw row outside play order")
        self.four_operator_mask = 0
        for patch_name, patch in self.patches.items():
            if patch.count == 4:
                pair_channel = self.routes.get(
                    patch_name, self.sfx_routes.get(patch_name)
                )
                self.four_operator_mask |= 1 << PAIR[pair_channel]
        self.fx = compile_fx(self, self.source_map, commands)


    def _frequency(self, midi):
        hz = 440 * 2 ** ((midi - 69) / 12)
        block = int(max(0, min(7, (midi - 69) // 12 + 4)))
        fnum = round(hz * (1 << 20) / (49716 * (1 << block)))
        while fnum > 1023 and block < 7:
            block += 1
            fnum = round(hz * (1 << 20) / (49716 * (1 << block)))
        if isinstance(midi, (Bend, Retrigger)):
            fnum = max(1, min(fnum, 1023))
        if not 1 <= fnum <= 1023:
            raise ValueError(f"MIDI {midi} exceeds OPL frequency range")
        return block, fnum

    def _off(self, ch, patch=None, keys=None):
        keys = keys if keys is not None else {}
        out = [(reg(ch, 0xB0), keys.get(ch, 0) & 0x1F)]
        if patch and patch.count == 4:
            out.append((reg(ch + 3, 0xB0), keys.get(ch + 3, 0) & 0x1F))
        return out

    def _writes(self, ch, name, note, wave, volume, configured, keys):
        patch = self.patches.get(name) or default(wave)
        if note in (0, 255) or not volume:
            return self._off(ch, patch, keys)
        block, fnum = self._frequency(note)
        lanes = (ch, ch + 3) if patch.count == 4 else (ch,)
        bend = isinstance(note, Bend)
        out = [] if bend else self._off(ch, patch, keys)
        changed = configured.get(ch) != patch
        if changed:
            for index, operator in enumerate(patch.ops):
                lane = lanes[index // 2]
                side = index % 2
                carrier = index == len(patch.ops) - 1
                tl = min(
                    63,
                    operator.tl
                    + (
                        round(-20 * log10(max(1, volume) / 100) / 0.75)
                        if carrier
                        else 0
                    ),
                )
                out.extend(
                    (
                        (opreg(lane, side, 0x20), operator.mul),
                        (opreg(lane, side, 0x40), tl),
                        (opreg(lane, side, 0x60), operator.ar << 4 | operator.dr),
                        (opreg(lane, side, 0x80), operator.sl << 4 | operator.rr),
                        (opreg(lane, side, 0xE0), operator.wave),
                    )
                )
            out.append((reg(ch, 0xC0), patch.pan | (patch.feedback << 1)))
            if patch.count == 4:
                out.append((reg(ch + 3, 0xC0), patch.pan))
            configured[ch] = patch
        elif not bend:
            lane = lanes[-1]
            operator = patch.ops[-1]
            tl = min(63, operator.tl + round(-20 * log10(max(1, volume) / 100) / 0.75))
            out.append((opreg(lane, 1, 0x40), tl))
        for lane in lanes:
            b0 = block << 2 | (fnum >> 8) | 32
            keys[lane] = b0
            out.extend(
                (
                    (reg(lane, 0xA0), fnum & 255),
                    (reg(lane, 0xB0), b0),
                )
            )
        return out

    def plan(self, rate, seed, events, mask=511):
        if not 0 <= mask <= 511:
            raise ValueError("OPL mask must be 0..511")
        active = None
        configured = {}
        keys = {}
        length = len(self.score.orders) * self.score.rows
        if self.model == 262:
            yield 0, [(0x105, 1), (0x104, self.four_operator_mask)]
        else:
            yield 0, [(0x01, 0x20)]
        for frame, index, notes in timeline(self, rate, seed, events):
            if index is None:
                if notes is None:
                    if active and mask & 256:
                        yield frame, self._off(
                            self.sfx_routes[active], self.patches.get(active), keys
                        )
                    active = None
                    continue
                name, note, wave, volume = notes
                ch = self.sfx_routes[name]
                if note not in (0, 255):
                    active = name
                if mask & 256 and note:
                    yield frame, self._writes(
                        ch, name, note, wave, volume, configured, keys
                    )
                continue
            writes = list(self.raw.get(index % length, ())) if index >= 0 else []
            for voice, note, wave, volume in notes:
                name = self.names[voice]
                if (active is None or self.routes[name] != self.sfx_routes[active]) and mask & (1 << voice):
                    writes.extend(
                        self._writes(
                            self.routes[name],
                            name,
                            note,
                            wave,
                            volume,
                            configured,
                            keys,
                        )
                    )
            yield frame, writes

    def metadata(self):
        return {
            "model": self.model,
            "clock_millihz": self.clock,
            "routes": self.routes,
            "sfx_routes": self.sfx_routes,
            "raw_rows": sorted(x + 1 for x in self.raw),
            "patches": {
                name: {"operators": p.count, "feedback": p.feedback, "pan": p.pan}
                for name, p in self.patches.items()
            },
        }
