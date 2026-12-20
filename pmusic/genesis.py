"""Compile a compact tracker score into YM2612 and PSG register writes.

The module has no audio renderer.  ``Genesis.plan`` is deliberately the
boundary between the friendly tracker source and a clocked chip host.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import log10

from .compiler import CELL, compile_text_with_map
from .score import decode
from .timeline import timeline
from .tracker_fx import extract, compile_fx, Bend, Retrigger


MASTER = {"ntsc": 53_693_175_000, "pal": 53_203_424_000}
FM_CLOCK = {region: value // 7 for region, value in MASTER.items()}
FM_ROUTES = {f"fm{i}": i - 1 for i in range(1, 7)}
PSG_ROUTES = {f"psg{i}": i - 1 for i in range(1, 4)} | {"noise": 3}
CARRIERS = (8, 8, 8, 8, 10, 14, 14, 15)
SLOTS = (0, 8, 4, 12)  # YM register offsets for operators 1, 2, 3, 4.


@dataclass(frozen=True)
class Operator:
    multiply: int
    total_level: int
    attack: int
    decay: int
    sustain_rate: int
    sustain_level: int
    release: int
    detune: int
    rate_scaling: int
    am_enable: int


@dataclass(frozen=True)
class FMPatch:
    algorithm: int
    feedback: int
    pan: int
    am: int
    pm: int
    operators: tuple[Operator, ...]


def _integer(value: str, low: int, high: int, what: str) -> int:
    try:
        result = int(value, 0)
    except ValueError as exc:
        raise ValueError(f"{what} must be an integer") from exc
    if not low <= result <= high:
        raise ValueError(f"{what} must be {low}..{high}")
    return result


def _route(value: str) -> str:
    value = value.lower()
    if value not in FM_ROUTES and value not in PSG_ROUTES:
        raise ValueError("route must be fm1..fm6, psg1..psg3 or noise")
    return value


def _channel_register(channel: int, register: int) -> int:
    """Map a logical FM channel to its banked YM2612 register address."""
    return register + channel % 3 + (0x100 if channel >= 3 else 0)


def _key_channel(channel: int) -> int:
    return channel % 3 + (4 if channel >= 3 else 0)


def _pan(value: str) -> int:
    result = {"l": 0x80, "r": 0x40, "lr": 0xc0}.get(value.lower())
    if result is None:
        raise ValueError("pan must be l, r or lr")
    return result


def _default_patch(wave: int) -> FMPatch:
    # All defaults use carrier 4.  The familiar tracker wave changes the
    # envelope and harmonic density without importing a game-specific preset.
    if wave == 3:
        op = Operator(1, 32, 31, 24, 0, 15, 8, 0, 0, 0)
        return FMPatch(7, 3, 0xc0, 0, 0, (op, op, op, op))
    attack = 30 if wave == 2 else 24
    carrier = Operator(1, 0, attack, 8, 0, 9, 7, 0, 0, 0)
    mod = Operator(2 if wave == 2 else 1, 72, 25, 10, 0, 8, 6, 0, 0, 0)
    return FMPatch(4 if wave == 2 else 0, 3, 0xc0, 0, 0,
                   (mod, mod, carrier, carrier))


class Genesis:
    """Genesis/Mega Drive authoring front end with a stable register plan."""

    model = 2612

    def __init__(self, source: str):
        source, commands = extract(source)
        self.routes: dict[str, str] = {}
        self.patches: dict[str, FMPatch] = {}
        self.noise: dict[str, tuple[bool, int]] = {}
        self.raw: dict[int, list[tuple[int, int]]] = {}
        self.sfx_routes: dict[str, str] = {}
        region: str | None = None
        pending_ops: dict[str, dict[int, Operator]] = {}
        plain: list[str] = []
        block: str | None = None
        for number, original in enumerate(source.splitlines(), 1):
            words = original.split("//", 1)[0].split()
            if not words:
                plain.append(original)
                continue
            command, *args = words
            command = command.lower()
            # Tracker cells deliberately take precedence over our top-level
            # directives.  A voice may therefore be named ``chip`` or ``raw``.
            if block is not None:
                plain.append(original)
                if command == "end":
                    block = None
                continue
            if command in {"pattern", "sfx", "instrument"}:
                plain.append(original)
                block = command
                continue
            try:
                if command == "chip":
                    if region is not None or len(args) != 2 or args[0].lower() != "genesis" or args[1].lower() not in MASTER:
                        raise ValueError("expected one chip genesis ntsc|pal")
                    region = args[1].lower()
                elif command == "route":
                    if len(args) != 2 or not args[0].isidentifier() or args[0] in self.routes:
                        raise ValueError("route syntax is: route lead fm1")
                    self.routes[args[0]] = _route(args[1])
                elif command == "sfxroute":
                    if len(args) != 2 or not args[0].isidentifier() or args[0] in self.sfx_routes:
                        raise ValueError("sfxroute syntax is: sfxroute hit noise")
                    self.sfx_routes[args[0]] = _route(args[1])
                elif command == "fm":
                    if len(args) != 6 or args[0] in self.patches:
                        raise ValueError("fm syntax is: fm lead 4 3 lr 0 0")
                    self.patches[args[0]] = FMPatch(
                        _integer(args[1], 0, 7, "algorithm"),
                        _integer(args[2], 0, 7, "feedback"), _pan(args[3]),
                        _integer(args[4], 0, 3, "AM sensitivity"),
                        _integer(args[5], 0, 7, "PM sensitivity"), ())
                    pending_ops[args[0]] = {}
                elif command == "op":
                    if len(args) != 12 or args[0] not in self.patches:
                        raise ValueError("op needs a preceding fm and: op lead 1 1 32 31 8 0 8 6 0 0 0")
                    slot = _integer(args[1], 1, 4, "operator")
                    if slot in pending_ops[args[0]]:
                        raise ValueError("operator appears twice")
                    pending_ops[args[0]][slot] = Operator(
                        _integer(args[2], 0, 15, "multiply"), _integer(args[3], 0, 127, "total level"),
                        _integer(args[4], 0, 31, "attack"), _integer(args[5], 0, 31, "decay"),
                        _integer(args[6], 0, 31, "sustain rate"), _integer(args[7], 0, 15, "sustain level"),
                        _integer(args[8], 0, 15, "release"), _integer(args[9], -3, 3, "detune"),
                        _integer(args[10], 0, 3, "rate scaling"),
                        _integer(args[11], 0, 1, "AM enable"))
                elif command == "noise":
                    if len(args) != 3 or args[0] in self.noise or args[1].lower() not in {"white", "periodic"}:
                        raise ValueError("noise syntax is: noise hats white 1")
                    self.noise[args[0]] = (args[1].lower() == "white",
                                           _integer(args[2], 0, 3, "noise rate"))
                elif command == "raw":
                    if len(args) != 3:
                        raise ValueError("raw syntax is: raw 1 0x22 0x0b")
                    row = _integer(args[0], 1, 4096, "raw row") - 1
                    address = _integer(args[1], 0, 0x200, "raw address")
                    value = _integer(args[2], 0, 255, "raw value")
                    self.raw.setdefault(row, []).append((address, value))
                else:
                    plain.append(original)
                    continue
                plain.append("")
            except ValueError as exc:
                raise ValueError(f"line {number}: {exc}") from exc
        if region is None:
            raise ValueError("expected chip genesis ntsc|pal")
        for name, patch in tuple(self.patches.items()):
            ops = pending_ops[name]
            if len(ops) != 4:
                raise ValueError(f"FM patch {name!r} needs four operators")
            self.patches[name] = FMPatch(patch.algorithm, patch.feedback, patch.pan,
                                         patch.am, patch.pm,
                                         tuple(ops[n] for n in range(1, 5)))
        self.region = region
        self.clock = FM_CLOCK[region]
        self.source = "\n".join(plain)
        self.data, mapping = compile_text_with_map(self.source)
        self.source_map = mapping
        self.score = decode(self.data)
        self.names = mapping.voices
        if self.score.patches:
            raise ValueError("Genesis uses fm/op patches, not PM02 instrument tables")
        if any(name not in self.routes for name in self.names):
            raise ValueError(f"voice {next(name for name in self.names if name not in self.routes)!r} has no route")
        if self.routes.keys() - set(self.names):
            raise ValueError(f"unknown route voice {sorted(self.routes.keys() - set(self.names))}")
        if len(set(self.routes.values())) != len(self.routes):
            raise ValueError("music routes must be unique")
        effects = {item[0] for item in self.score.effects}
        if self.sfx_routes.keys() - effects:
            raise ValueError(f"unknown SFX route {sorted(self.sfx_routes.keys())}")
        if effects - self.sfx_routes.keys():
            raise ValueError(f"SFX {next(iter(effects - self.sfx_routes.keys()))!r} has no route")
        if self.patches.keys() - (set(self.names) | effects):
            raise ValueError(f"unknown FM patch {sorted(self.patches.keys())}")
        if self.noise.keys() - (set(self.names) | effects):
            raise ValueError(f"unknown noise definition {sorted(self.noise.keys())}")
        for name in self.patches:
            route = self.routes.get(name, self.sfx_routes.get(name))
            if route not in FM_ROUTES:
                raise ValueError(f"FM patch {name!r} needs an FM route")
        for name in self.noise:
            route = self.routes.get(name, self.sfx_routes.get(name))
            if route != "noise":
                raise ValueError(f"noise definition {name!r} needs the noise route")
        if any(row >= len(self.score.orders) * self.score.rows for row in self.raw):
            raise ValueError("raw row outside play order")
        self.fx = compile_fx(self, mapping, commands)


    def _frequency(self, midi: int) -> tuple[int, int]:
        """Return YM2612 block and f-number for a MIDI note."""
        hz = 440.0 * 2.0 ** ((midi - 69) / 12.0)
        block = int(max(0, min(7, (midi - 69) // 12 + 4)))
        fnum = round(hz * 144 * 2 ** (21 - block) * 1000 / self.clock)
        while fnum > 2047 and block < 7:
            block += 1
            fnum = round(hz * 144 * 2 ** (21 - block) * 1000 / self.clock)
        if isinstance(midi, (Bend, Retrigger)):
            fnum = max(1, min(fnum, 2047))
        if not 1 <= fnum <= 2047:
            raise ValueError(f"MIDI {midi} exceeds YM2612 frequency range")
        return block, fnum

    def _fm_writes(self, route: str, name: str, note: int, wave: int, volume: int,
                   configured: dict[int, FMPatch]) -> list[tuple[int, int]]:
        channel = FM_ROUTES[route]
        key = _key_channel(channel)
        if note in (0, 255) or not volume:
            return [(0x28, key)]
        block, fnum = self._frequency(note)
        if isinstance(note, Bend):
            return [(_channel_register(channel, 0xa4), block << 3 | (fnum >> 8)),
                    (_channel_register(channel, 0xa0), fnum & 255)]
        patch = self.patches.get(name) or _default_patch(wave)
        writes = [(0x28, key)]
        changed = configured.get(channel) != patch
        for slot_index, (slot, op) in enumerate(zip(SLOTS, patch.operators)):
            carrier = CARRIERS[patch.algorithm] & (1 << slot_index)
            attenuation = round(-20 * log10(max(1, volume) / 100) / .75) if carrier else 0
            tl = min(127, op.total_level + attenuation)
            base = lambda reg: _channel_register(channel, reg + slot)
            if changed:
                detune = abs(op.detune) | (4 if op.detune < 0 else 0)
                writes.extend(((base(0x30), detune << 4 | op.multiply),
                               (base(0x40), tl), (base(0x50), op.rate_scaling << 6 | op.attack),
                               (base(0x60), op.am_enable << 7 | op.decay), (base(0x70), op.sustain_rate),
                               (base(0x80), op.sustain_level << 4 | op.release)))
            elif carrier:
                writes.append((base(0x40), tl))
        if changed:
            writes.extend(((_channel_register(channel, 0xb0), patch.feedback << 3 | patch.algorithm),
                           (_channel_register(channel, 0xb4), patch.pan | patch.am << 4 | patch.pm)))
            configured[channel] = patch
        writes.extend(((_channel_register(channel, 0xa4), block << 3 | (fnum >> 8)),
                       (_channel_register(channel, 0xa0), fnum & 255), (0x28, key | 0xf0)))
        return writes

    def _psg_writes(self, route: str, name: str, note: int, volume: int) -> list[tuple[int, int]]:
        channel = PSG_ROUTES[route]
        if note in (0, 255) or not volume:
            return [(0x200, 0x90 | channel << 5 | 15)]
        attenuation = 15 - round(volume * 15 / 100)
        if channel == 3:
            # E7 uses the PSG3 tone as a clock. The default avoids that
            # coupling, mapping low/mid/high tracker notes to E6/E5/E4.
            white, noise_rate = self.noise.get(name, (True, 2 if note < 60 else 1 if note < 72 else 0))
            return [(0x200, 0xe0 | (4 if white else 0) | noise_rate),
                    (0x200, 0xf0 | attenuation)]
        hz = 440.0 * 2.0 ** ((note - 69) / 12.0)
        period = max(1, min(1023, round(MASTER[self.region] / (15 * 1000 * 32 * hz))))
        pitch = [(0x200, 0x80 | channel << 5 | (period & 15)), (0x200, period >> 4)]
        if not isinstance(note, Bend):
            pitch.append((0x200, 0x90 | channel << 5 | attenuation))
        return pitch

    def _writes(self, route: str, name: str, note: int, wave: int, volume: int,
                configured: dict[int, FMPatch]) -> list[tuple[int, int]]:
        return (self._fm_writes(route, name, note, wave, volume, configured)
                if route in FM_ROUTES else self._psg_writes(route, name, note, volume))

    def plan(self, rate: int, seed: int, events, mask: int = 511):
        """Yield ``(absolute_frame, [(address, value), ...])`` in stable order."""
        if not 0 <= mask <= 511:
            raise ValueError("Genesis mask must be 0..511")
        active_sfx_route: str | None = None
        configured: dict[int, FMPatch] = {}
        length = len(self.score.orders) * self.score.rows
        for frame, index, notes in timeline(self, rate, seed, events):
            if index is None:
                if notes is None:
                    if active_sfx_route is not None:
                        if mask & 256:
                            yield frame, self._writes(active_sfx_route, "", 255, 0, 0, configured)
                        active_sfx_route = None
                    continue
                name, note, wave, volume = notes
                route = self.sfx_routes.get(name)
                if route is None:
                    raise ValueError(f"SFX {name!r} has no route")
                writes = []
                if note not in (0, 255) and active_sfx_route is not None and active_sfx_route != route:
                    if mask & 256:
                        writes.extend(self._writes(active_sfx_route, "", 255, 0, 0, configured))
                if note not in (0, 255):
                    active_sfx_route = route
                if mask & 256 and note:
                    writes.extend(self._writes(route, name, note, wave, volume, configured))
                if writes:
                    yield frame, writes
                continue
            writes = list(self.raw.get(index % length, ())) if index >= 0 else []
            if any(address != 0x200 and (0x30 <= address % 0x100 <= 0x9f or
                                         0xb0 <= address % 0x100 <= 0xb4)
                   for address, _ in writes):
                # A raw patch/pan write wins over the declarative cache.
                configured.clear()
            for voice, note, wave, volume in notes:
                route = self.routes[self.names[voice]]
                if route == active_sfx_route:
                    continue
                if mask & (1 << voice):
                    writes.extend(self._writes(route, self.names[voice], note, wave, volume, configured))
            yield frame, writes

    def metadata(self) -> dict:
        return {"model": self.model, "clock_millihz": self.clock, "region": self.region,
                "routes": self.routes, "sfx_routes": self.sfx_routes,
                "noise": {name: {"white": white, "rate": rate}
                          for name, (white, rate) in self.noise.items()},
                "patches": {name: {"algorithm": patch.algorithm, "feedback": patch.feedback,
                                     "pan": patch.pan, "am": patch.am, "pm": patch.pm,
                                     "operators": [operator.__dict__ for operator in patch.operators]}
                            for name, patch in self.patches.items()},
                "raw_rows": sorted(row + 1 for row in self.raw)}
