"""Block-independent transport for a running game or a recorded replay."""
import ctypes as c
from struct import Struct
from zlib import crc32
from .native import library, save
from .project import Project

_HEADER = Struct("<4sIQQIBII")
_CRC = Struct("<I")


class Scene:
    """One live instance. All commands take effect before the next frame."""
    def __init__(self, project, music=255, effects=65535, *, record=False):
        self.recording = [] if record else None
        self.project = p = project
        self.lib = lib = library()
        self.music = d = c.create_string_buffer(lib.pm_dir_size())
        self.effects = f = c.create_string_buffer(lib.pm_fx_size())
        if not lib.pm_dir_init(d, p.rate, p.seed):
            raise ValueError("invalid director settings")
        for i, (data, mask) in enumerate(p.scores):
            if not lib.pm_dir_add(d, data, len(data), mask):
                raise ValueError(f"bad section {p.sections[i]}")
        for i, edge in enumerate(p.edges):
            if not lib.pm_dir_edge(d, *edge):
                raise ValueError(f"bad edge {i}")
        if not lib.pm_dir_start(d):
            raise ValueError("cannot start music")
        lib.pm_dir_solo(d, music)
        if not lib.pm_fx_init(f, p.bank, len(p.bank), p.rate, p.seed ^ 0x9e3779b9):
            raise ValueError("invalid effect bank")
        for i, (settings, parts) in enumerate(p.fx):
            if not lib.pm_fx_add(f, *settings):
                raise ValueError(f"bad effect {p.effects[i]}")
            for part in parts:
                if not lib.pm_fx_layer(f, i, *part):
                    raise ValueError(f"bad layer {part[0]!r} in {p.effects[i]}")
        if not lib.pm_fx_start(f):
            raise ValueError("cannot start effects")
        lib.pm_fx_mask(f, effects)
        self.frame = self.index = 0
        self.paused = False
        self.transitions = [(0, p.sections[0])]
        self.rejected = []

    def command(self, op, *args):
        self.project.validate([[self.frame, op, *args]], live=True)
        if self.recording is not None:
            self.recording.append([self.frame, op, *args])
        return self._apply(op, *args)

    def _apply(self, op, *args):
        lib, p = self.lib, self.project
        if op in ("pause", "resume"):
            self.paused = op == "pause"
            return True
        if op == "set":
            return bool(lib.pm_dir_set(self.music, p.params.index(args[0]), args[1]))
        if op == "mask":
            return bool(lib.pm_dir_mask(self.music, args[0]))
        if op == "play":
            return bool(lib.pm_fx_play(self.effects, p.effects.index(args[0]), *args[1:]))
        if op == "stop":
            return bool(lib.pm_fx_stop(self.effects, p.effects.index(args[0])))
        raise ValueError(f"unknown game command {op}")

    def chunks(self, frames=None, block=1024):
        """Read up to frames more, pausing transport clocks during game pauses."""
        p, lib = self.project, self.lib
        if not 1 <= block <= 65536 or (frames is not None and frames < 0):
            raise ValueError("bad scene duration or block")
        # At most one section change can occur between observations.
        block = min(block, p.rate*15//p.bpm)
        pcm = c.create_string_buffer(block*4)
        end = p.frames if frames is None else self.frame + frames
        while self.frame < end:
            stop = end
            while self.index < len(p.events):
                at, op, *args = p.events[self.index]
                if at > self.frame:
                    stop = min(stop, at)
                    break
                if self.recording is not None:
                    self.recording.append(list(p.events[self.index]))
                if not self._apply(op, *args):
                    self.rejected.append(p.events[self.index])
                self.index += 1
            n = min(block, stop - self.frame)
            if self.paused:
                result = bytes(n*4)
            else:
                lib.pm_scene_render(self.music, self.effects, pcm, n)
                section = p.sections[lib.pm_dir_section(self.music)]
                if section != self.transitions[-1][1]:
                    offset = lib.pm_dir_entered(self.music) - lib.pm_dir_frame(self.music)
                    self.transitions.append((self.frame + n + offset, section))
                result = pcm[:n*4]
            self.frame += n
            yield result

    def snapshot(self):
        d = save(self.lib.pm_dir_save, self.music)
        f = save(self.lib.pm_fx_save, self.effects)
        data = _HEADER.pack(b"SCN1", self.project.id, self.frame, self.lib.pm_dir_frame(self.music),
                            self.index, self.paused, len(d), len(f)) + d + f
        return data + _CRC.pack(crc32(data))

    @classmethod
    def restore(cls, project, data):
        if len(data) < _HEADER.size+4 or crc32(data[:-4]) != _CRC.unpack(data[-4:])[0]:
            raise ValueError("damaged scene snapshot")
        magic, resource, frame, active, index, paused, nd, nf = _HEADER.unpack_from(data)
        events = project.events
        if (magic != b"SCN1" or resource != project.id or len(data) != _HEADER.size+nd+nf+4
            or paused > 1 or active > frame or index > len(events)
            or (index and events[index-1][0] >= frame)
            or (index < len(events) and events[index][0] < frame)):
            raise ValueError("incompatible scene snapshot")
        scene = cls(project)
        lib = scene.lib
        cut = _HEADER.size+nd
        if (not lib.pm_dir_load(scene.music, data[_HEADER.size:cut], nd)
                or not lib.pm_fx_load(scene.effects, data[cut:-4], nf)
                or lib.pm_dir_frame(scene.music) != active or lib.pm_fx_frame(scene.effects) != active):
            raise ValueError("invalid scene state")
        scene.frame, scene.index, scene.paused = frame, index, bool(paused)
        scene.transitions = [(frame, project.sections[lib.pm_dir_section(scene.music)])]
        return scene
