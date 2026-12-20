"""Bounded streaming host for timestamped chip registers."""
import ctypes as c
from functools import cache
from pathlib import Path
from .host import ROOT, LIB
from .toolchain import compile_c, compile_cpp


class Write(c.Structure):
    _fields_ = [('frame', c.c_uint64), ('address', c.c_uint16), ('value', c.c_uint8)]


@cache
def library(device):
    folder = ROOT / "native/chips"
    sources = [folder / "stream.c", folder / "pm_chip.c"]
    modules = {
        "sid": ("sid/sid.c", "sid/sid_filter.c"),
        "nes": ("nes/nes.c",),
        "genesis": ("genesis.cpp", "ym2612/ym2612.cpp", "psg/psg.c"),
        "opl": ("opl/opl.cpp",),
    }
    sources.extend(folder / name for name in modules[device])
    opts = dict(defines=[] if device == "sid" else ["PM_" + device.upper()])
    compile_module = compile_cpp if device in ("genesis", "opl") else compile_c
    path = LIB.with_stem("pm_" + device)
    deps = [*sources, *(src.with_suffix(".h") for src in sources)]
    deps.append(Path(__file__))
    if compile_module is compile_cpp:
        deps.append(folder / "fm_math.h")
    if not path.exists() or any(p.stat().st_mtime_ns > path.stat().st_mtime_ns for p in deps if p.exists()):
        exports = ["stream_size", "stream_init", "stream_render", "stream_close"]
        if device == "nes":
            exports.append("stream_memory")
        compile_module(sources, path, exports=exports, **opts)
    lib = c.CDLL(str(path))
    lib.pm_stream_size.restype = c.c_size_t
    ptr, u32 = c.c_void_p, c.c_uint32
    lib.pm_stream_init.argtypes = [ptr, u32, c.c_uint64, u32, c.c_uint64]
    lib.pm_stream_render.argtypes = [ptr, ptr, u32, c.POINTER(Write), c.c_size_t]
    lib.pm_stream_close.argtypes = [ptr]
    lib.pm_stream_close.restype = None
    if device == "nes":
        lib.pm_stream_memory.argtypes = [ptr, c.c_char_p, c.c_size_t]
    return lib


def stream(plan, rate, clock, model, mute, frames, block=1024, memory=None):
    if not 1 <= block <= 1024:
        raise ValueError("chip block must be 1..1024")
    devices = {6581: "sid", 8580: "sid", 2612: "genesis", 203: "nes", 3812: "opl", 262: "opl"}
    if model not in devices or (memory is not None and model != 203):
        raise ValueError("invalid chip or ROM")
    lib = library(devices[model])
    state = c.create_string_buffer(lib.pm_stream_size())
    if not lib.pm_stream_init(state, rate, clock, model, mute):
        raise ValueError("invalid chip configuration")
    try:
        if memory is not None and not lib.pm_stream_memory(state, memory, len(memory)):
            raise ValueError("invalid DPCM bank")
        yield from _render(lib, state, plan, frames, block)
    finally:
        lib.pm_stream_close(state)


def _render(lib, state, plan, frames, block):
    pcm = c.create_string_buffer(4 * block)
    at = 0
    pending = next(plan, None)
    while frames is None or at < frames:
        n = block if frames is None else min(block, frames - at)
        writes = []
        while pending and pending[0] < at + n:
            writes.extend((pending[0], addr, value) for addr, value in pending[1])
            pending = next(plan, None)
        buf = (Write * len(writes))(*writes) if writes else None
        if not lib.pm_stream_render(state, pcm, n, buf, len(writes)):
            raise ValueError(f"bad register schedule at frame {at}")
        yield pcm.raw if n == block else pcm[:4*n]
        at += n
