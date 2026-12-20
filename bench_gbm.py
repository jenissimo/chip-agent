"""Compare four encodings of the same frozen score in the shipping GBM decoder."""
import ctypes as c
from copy import deepcopy
from statistics import median
import subprocess
from time import perf_counter_ns
from unittest.mock import patch

from pmusic.gbm_core import build, encoder
from pmusic import gbm
from pmusic.compiler import compile_text
from pmusic.freeze import freeze
from pmusic.host import BUILD, LIB, ROOT
from pmusic.inspect_score import describe
from pmusic.toolchain import compile_c


def variants():
    text = (ROOT / "examples/lanterns.pm").read_text(encoding="utf8")
    data = freeze(compile_text(text), 41)
    with patch.object(gbm, "encode_song", wraps=encoder.encode_song) as capture:
        packed, _ = gbm.export(data, describe(data), "playdate", allow_lossy=True)
    song, = capture.call_args.args
    flat = deepcopy(song)
    # Give each order and voice its own pattern, leaving the SFX bank intact.
    for order in flat["orders"]:
        for lane, pattern in enumerate(order["pat"]):
            order["pat"][lane] = len(flat["patterns"])
            flat["patterns"].append(song["patterns"][pattern])
    return {
        "literal": encoder.encode_song(flat, names=True, rle=False, share_streams=False),
        "rle": encoder.encode_song(flat, names=True, share_streams=False),
        "dictionary": encoder.encode_song(song, names=True, share_streams=False),
        "shared": packed,
    }


def main():
    build.main()
    path = LIB.with_stem("gbm_ticks")
    compile_c([ROOT / "pmusic/gbm_core/tools/bench_ticks.c", *build.SOURCES[1:]], path, exports=["ticks"])
    ticks = c.CDLL(str(path)).pm_ticks
    ticks.argtypes, ticks.restype = [c.c_char_p, c.c_uint], c.c_uint
    blobs = variants()
    directory = BUILD / "gbm-cost"
    directory.mkdir(exist_ok=True)
    for name, data in blobs.items():
        score, wav = directory / (name + ".gbm"), directory / (name + ".wav")
        score.write_bytes(data)
        subprocess.run([build.OUT, score, wav, "--loops", "2"], check=True)
        if wav.read_bytes() != (directory / "literal.wav").read_bytes():
            raise ValueError(f"PCM mismatch in {name}")
    count = 500_000
    expected = ticks(blobs["shared"], count)
    timings = {name: [] for name in blobs}
    keys = list(blobs)
    for _ in range(8):
        for name in keys:
            start = perf_counter_ns()
            progress = ticks(blobs[name], count)
            timings[name].append((perf_counter_ns() - start) / count)
            if not expected or progress != expected:
                raise ValueError(f"sequencer mismatch in {name}")
        keys.append(keys.pop(0))
    for name, times in timings.items():
        print(f"{name:12} {len(blobs[name]):5} bytes  {median(times):6.1f} ns/tick")


if __name__ == "__main__":
    main()
