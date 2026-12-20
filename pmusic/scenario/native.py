"""ctypes bindings to the two independent real-time hosts."""
import ctypes as c
from functools import cache

from ..host import ROOT, LIB
from ..toolchain import compile_c


@cache
def library():
    ptr, u, i, size = c.c_void_p, c.c_uint32, c.c_int32, c.c_size_t
    signatures = {
        "scene_render": (None, ptr, ptr, ptr, u),
        "dir_init": (i, ptr, u, u),
        "dir_add": (i, ptr, ptr, size, u),
        "dir_edge": (i, ptr, *([u]*9)),
        "dir_set": (i, ptr, u, u),
        "dir_solo": (None, ptr, u),
        "dir_entered": (c.c_uint64, ptr),
        "dir_section": (u, ptr),
        "fx_init": (i, ptr, ptr, size, u, u),
        "fx_add": (i, ptr, u, u, u, u),
        "fx_layer": (i, ptr, u, c.c_char_p, u, u, i),
        "fx_play": (i, ptr, u, u, i),
        "fx_stop": (i, ptr, u),
    }
    for prefix in ("dir_", "fx_"):
        for name, sig in {
            "size": (size,), "start": (i, ptr), "mask": (i if prefix == "dir_" else None, ptr, u),
            "frame": (c.c_uint64, ptr), "save": (size, ptr, ptr, size),
            "load": (i, ptr, ptr, size)
        }.items():
            signatures[prefix + name] = sig
    sources = [ROOT / "native" / (name + ".c") for name in
               ("scene", "director/director", "layers/layers", "pm", "pm_state")]
    path = LIB.with_stem("pm_scene")
    if not path.exists() or any(p.stat().st_mtime_ns > path.stat().st_mtime_ns
                                for src in sources for p in (src, src.with_suffix(".h"))):
        compile_c(sources, path, exports=signatures)
    lib = c.CDLL(str(path))
    for name, (result, *args) in signatures.items():
        fn = getattr(lib, "pm_" + name)
        fn.restype, fn.argtypes = result, args
    return lib


def save(fn, state):
    n = fn(state, None, 0)
    buf = c.create_string_buffer(n)
    if not n or fn(state, buf, n) != n:
        raise ValueError("cannot snapshot scene")
    return buf.raw
