"""Versioned game log. All times in this format are absolute stereo frames."""
from collections import deque
import json
from pathlib import Path
from zlib import crc32

from ..compiler import compile_text_with_map
from ..composition import expand

GRID = {"row": 1, "beat": 4, "bar": 16, "phrase": 64}


def integer(x, low=0, high=2**32-1):
    if type(x) is not int or not low <= x <= high:
        raise ValueError(f"expected {low}..{high}, got {x!r}")
    return x


def names(values, limit):
    if (not isinstance(values, (list, dict)) or len(values) > limit or
        not all(isinstance(k, str) and k.isidentifier() for k in values) or
        len(set(values)) != len(values)):
        raise ValueError(f"expected up to {limit} unique identifiers")
    return tuple(values)


def unpack(item, required, optional=""):
    need = required.split()
    if not isinstance(item, dict) or not set(need) <= item.keys() <= set(need + optional.split()):
        raise ValueError(f"expected fields {required}, optional {optional}")
    return (item[k] for k in need)


class Project:
    def __init__(self, path):
        self.path = Path(path)
        self._config = cfg = json.loads(self.path.read_text(encoding="utf-8-sig"))
        version, rate, seed, frames, params, sections, edges, bank, effects, events = unpack(
            cfg, "version rate seed frames parameters sections edges bank effects events")
        if integer(version) != 1 or rate not in (22050, 44100, 48000):
            raise ValueError("expected scene v1 at 22050, 44100 or 48000 Hz")
        self.rate, self.seed = integer(rate), integer(seed)
        self.frames = integer(frames, 1, (2**32-45)//4)
        self.params, self.sections, self.effects = names(params, 8), names(sections, 8), names(effects, 16)
        if not isinstance(params, list) or not self.effects or not self.sections or not isinstance(sections, dict) or not isinstance(effects, dict):
            raise ValueError("sections and effects must be objects with at least one section and one effect, parameters must be a list")
        self.id = crc32(json.dumps(cfg, separators=(",", ":")).encode())

        def resource(filename):
            if not isinstance(filename, str):
                raise ValueError("expected score filename")
            source = self.path.parent / filename
            text = source.read_text(encoding="utf-8-sig")
            if source.suffix == ".pma":
                text = expand(text, self.seed)
            data, mapping = compile_text_with_map(text)
            self.id = crc32(data, self.id)
            return data, mapping.voices

        self.scores = []
        self.voices = ()
        for key, section in sections.items():
            filename, = unpack(section, "score", "mask")
            data, lanes = resource(filename)
            if self.scores and (self.scores[0][0][4:6] != data[4:6] or lanes != self.voices):
                raise ValueError("all sections need the same tempo and voice layout")
            self.voices = lanes
            self.scores.append((data, integer(section.get("mask", 255), 0, 255)))
        self.bpm = int.from_bytes(self.scores[0][0][4:6], "little")
        self.bank, _ = resource(bank)
        self.edges = []
        if not isinstance(edges, list) or len(edges) > 32:
            raise ValueError("expected at most 32 edges")
        for edge in edges:
            a, b, param, low, high, direction, priority, hold, grid = unpack(
                edge, "from to param low high direction priority hold grid")
            if not isinstance(grid, str) or grid not in GRID or direction not in ("up", "down") or a == b:
                raise ValueError(f"bad transition {edge}")
            self.edges.append((self.sections.index(a), self.sections.index(b), self.params.index(param),
                               integer(low, 0, 99), integer(high, low+1, 100), int(direction == "up"),
                               integer(priority, 0, 255), integer(hold, 0, 4096), GRID[grid]))
        self.fx = []
        for effect in effects.values():
            priority, layers = unpack(effect, "priority layers", "cooldown limit period")
            if not isinstance(layers, list) or not 1 <= len(layers) <= 4:
                raise ValueError("expected 1..4 layers")
            settings = (integer(priority, 0, 255), integer(effect.get("cooldown", 0)),
                        integer(effect.get("limit", 1), 1, 8), integer(effect.get("period", 0)))
            parts = []
            for layer in layers:
                name, = unpack(layer, "name", "delay gain pan")
                if not isinstance(name, str) or not name.isascii() or "\0" in name:
                    raise ValueError("invalid layer name")
                parts.append((name.encode(), integer(layer.get("delay", 0)),
                              integer(layer.get("gain", 100), 0, 100), integer(layer.get("pan", 0), -100, 100)))
            self.fx.append((settings, parts))
        self.events = self.validate(events)

    def validate(self, events, *, live=False):
        if not isinstance(events, list):
            raise ValueError("events must be a list")
        last = 0
        for item in events:
            if not isinstance(item, list) or len(item) < 2:
                raise ValueError(f"bad event {item}")
            frame, op, *args = item
            last = integer(frame, last, 2**63-1 if live else self.frames-1)
            if op == "set" and len(args) == 2:
                self.params.index(args[0])
                integer(args[1], 0, 100)
            elif op == "mask" and len(args) == 1:
                integer(args[0], 0, 255)
            elif op == "play" and len(args) == 3:
                self.effects.index(args[0])
                integer(args[1], 0, 100)
                integer(args[2], -100, 100)
            elif op == "stop" and len(args) == 1:
                self.effects.index(args[0])
            elif op not in ("pause", "resume") or args:
                raise ValueError(f"bad event {item}")
        return tuple(tuple(e) for e in events)

    def replay_json(self, events, frames):
        """Keep the project-relative resource paths and replace its timeline."""
        integer(frames, 1, (2**32-45)//4)
        log = self.validate(events, live=True)
        if log and log[-1][0] >= frames:
            raise ValueError("render at least one frame after the last command")
        return json.dumps(dict(self._config, frames=frames, events=log), indent=2)

    def paths(self):
        """One shortest prefix to every reachable edge, even in cyclic graphs."""
        queue = deque([(0, [])])
        seen, paths = {0}, {}
        while queue:
            node, prefix = queue.popleft()
            for i, (a, b, *_) in enumerate(self.edges):
                if a != node:
                    continue
                paths[i] = prefix + [i]
                if b not in seen:
                    seen.add(b)
                    queue.append((b, paths[i]))
        return paths, [name for i, name in enumerate(self.sections) if i not in seen]
