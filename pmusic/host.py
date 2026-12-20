"""Build the shared runtime and expose one stream of interleaved PCM."""
import ctypes as c
import os
import sys
from pathlib import Path

from .toolchain import compile_c

ROOT = Path(__file__).resolve().parents[1]
ASSETS = Path(__file__).resolve().parent / "_assets"
if ASSETS.is_dir():
    from . import __version__
    import platform
    ROOT = ASSETS
    cache = Path(os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_CACHE_HOME") or Path.home()/".cache")
    BUILD = cache / "chip-agent" / __version__ / (sys.platform + "-" + platform.machine())
else:
    BUILD = ROOT / "build"
LIB = BUILD / ("pm.dll" if os.name == "nt" else "libpm.dylib" if sys.platform == "darwin" else "libpm.so")


def build():
    compile_c([ROOT / "native/pm.c"], LIB, exports=("init", "size", "music", "mask", "sfx", "render"))


class Player:
    def __init__(self, data, rate=44100, seed=1, music=True):
        if not LIB.exists() or any((ROOT / "native" / f).stat().st_mtime_ns > LIB.stat().st_mtime_ns
                                   for f in ("pm.h", "pm.c")):
            build()
        lib = self.lib = c.CDLL(str(LIB))
        ptr, u32 = c.c_void_p, c.c_uint32
        lib.pm_size.restype = c.c_size_t
        lib.pm_init.argtypes = [ptr, c.c_char_p, c.c_size_t, u32, u32]
        lib.pm_music.argtypes = [ptr, c.c_int]
        lib.pm_music.restype = None
        lib.pm_mask.argtypes = [ptr, c.c_uint16]
        lib.pm_mask.restype = None
        lib.pm_sfx.argtypes = [ptr, c.c_char_p]
        lib.pm_render.argtypes = [ptr, ptr, u32]
        lib.pm_render.restype = None
        self.state = c.create_string_buffer(lib.pm_size())
        self.data = data
        if not lib.pm_init(self.state, data, len(data), rate, seed):
            raise ValueError("invalid PM01/PM02 file or sample rate")
        lib.pm_music(self.state, music)

    def trigger(self, name):
        if "\0" in name or not self.lib.pm_sfx(self.state, name.encode("ascii")):
            raise ValueError(f"unknown or rejected effect {name!r}")

    def mask(self, bits):
        """Choose audible music voices and the SFX bus without pausing playback."""
        if not isinstance(bits, int) or not 0 <= bits <= 0x1ff:
            raise ValueError("mask must be an integer in 0..0x1ff")
        self.lib.pm_mask(self.state, bits)

    def chunks(self, frames=None, events=(), block=2048):
        if block < 1 or block > 65536:
            raise ValueError("block must be 1..65536")
        buf = c.create_string_buffer(block * 4)
        at = 0
        for stop, name in [*events, (frames, None)]:
            if stop is not None and stop < at:
                raise ValueError("events must be ordered and inside the render")
            while stop is None or at < stop:
                n = block if stop is None else min(block, stop - at)
                self.lib.pm_render(self.state, buf, n)
                yield buf[:n * 4]
                at += n
            if name is not None:
                self.trigger(name)
