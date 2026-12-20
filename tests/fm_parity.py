"""Compare the same PMChipBackend register traces across two source trees."""
import random
import hashlib
import json
import wave
import argparse
import array
import math
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pmusic.toolchain import compile_cpp

OUT = ROOT / "build/fm-parity"


def compile_probe(root, name):
    chips = root / "native/chips"
    sources = [ROOT/"tests/fm_probe.cpp", chips/"ym2612/ym2612.cpp", chips/"opl/opl.cpp"]
    # The previous adapter can be compiled from an external checkout.
    vendor = root / "native/vendor/ymfm"
    if name == "ref" and vendor.is_dir():
        sources.extend(vendor/f"ymfm_{n}.cpp" for n in ("opn", "opl", "adpcm", "pcm", "ssg"))
    exe = OUT / (name + (".exe" if os.name == "nt" else ""))
    compile_cpp(sources, exe, includes=[root], defines=["_CRT_SECURE_NO_WARNINGS"])
    return exe


def traces():
    base = [(0xa4, 0x22), (0xa0, 0x56), (0xb4, 0xc0)]
    for i in range(4):
        base += [(reg + 4*i, val) for reg, val in
                 [(0x30, i+1), (0x40, 8*i), (0x50, 31), (0x80, 15)]]
    start = [(0x28, 0xf0), (-1, 4096)]
    for alg in range(8):
        yield 2612, f"algorithm{alg}", base + [(0xb0, alg)] + start
    for name, extra in {
        "feedback": [(0xb0, 0x3f)],
        "detune": [(0x30, 0x31)],
        "lfo": [(0x22, 15), (0xb4, 0xf7), (0x60, 128)],
        "envelope": [(0x50, 24), (0x60, 22), (0x70, 18), (0x80, 0x3f)],
        "pan": [(0xb4, 128)],
    }.items():
        yield 2612, name, base + [(0xb0, 7)] + extra + start + [(0x28, 0), (-1, 2048)]
    for shape in range(8,16):
        yield 2612, f"ssg{shape}", base + [(0xb0, 7), (0x90, shape), (0x70, 25)] + start
    yield 2612, "dac", [(0x1b6, 0xc0), (0x2b, 128)] + [
        op for n in range(256) for op in [(0x2a, n), (-1, 3)]]
    for dt in range(8):
        writes = [(0x30, dt<<4 | 1), (0xb0, 7), (0x28, 0x10)]
        for code in range(32):
            writes += [(0xa4, (code//4)*8 + (0,3,4,5)[code%4]),
                       (0xa0, 160 if code%4 else 240), (-1, 300)]
        yield 2612, f"dt{dt}", base + writes
    for depth in range(8):
        yield 2612, f"pm{depth}", base + [(0xb0, 7), (0x22, 8+depth), (0xb4, 192+depth),
                                           (0x28, 0xf0), (-1, 16384)]
    for n in range(6):
        bank = 256 if n >= 3 else 0
        writes = [(addr+bank+n%3,v) for addr,v in base]
        key = 0xf0 + n + (n>=3)
        yield 2612, f"voice{n}", writes + [(0x28, key), (-1, 1024), (-2, 1<<n), (-1, 500),
                                             (-2, 0), (-1, 256), (0x28,key&7), (-1, 1024)]
    yield 2612, "ch3", [(addr+2,v) for addr,v in base] + [
        (0x27,64), (0xac,32), (0xa8,140), (0xad,39), (0xa9,55), (0xae,35), (0xaa,30),
        (0x28,242), (-1,4096)]
    for model in (3812, 262):
        mode = [(0x105, 1)] if model == 262 else [(1, 32)]
        pair = [(reg+i, val) for i in (0,3) for reg,val in
                [(0x20, 0x21), (0x40, 22 if not i else 0), (0x60, 0xf0), (0x80, 15)]]
        key = [(0xa0, 0x98), (0xb0, 0x31), (-1, 4096)]
        for shape in range(8 if model == 262 else 4):
            yield model, f"wave{shape}", mode + pair + [(0xc0, 0x30), (0xe3, shape)] + key
        for name, extra in {
            "additive": [(0xc0, 0x31)],
            "feedback": [(0xc0, 0x3e)],
            "lfo": [(0xbd, 0xc0), (0x23, 0xe1)],
            "ksl": [(0x43, 0xc0)],
            "envelope": [(0x63, 0x9b), (0x83, 0x5f)],
        }.items():
            yield model, name, mode + pair + [(0xc0, 0x30)] + extra + key + [(0xb0, 0x11), (-1, 2048)]
        for mul in range(16):
            yield model, f"ratio{mul}", mode + pair + [(0xc0, 0x30), (0x23, 0x20|mul)] + key
        for octave in range(8):
            yield model, f"pitch{octave}", mode + pair + [(0xc0, 0x30), (0xbd,192),
                (0x23, 0xf1), (0x43, 0x40), (0xa0, 0x39), (0xb0, 35+4*octave), (-1, 15000)]
        drums = [(a+16+j,v) for j in range(3) for a,v in pair]
        for bit in range(5):
            yield model, f"rhythm{bit}", mode + drums + [
                w for j in range(6,9) for w in [(0xc0+j, 0x30), (0xa0+j, 0x75), (0xb0+j, 0x11)]
            ] + [(0xbd, 32 | 1 << bit), (-1, 4096)]
    for alg in range(4):
        yield 262, f"four{alg}", mode + [(0x104, 1), (-1, 1)] + pair + [(a+8,v) for a,v in pair] + [
            (0xa3, 0x98), (0xb3, 0x11), (0xc0, 48 | (alg & 1)), (0xc3, 48 | (alg >> 1))] + key


    yield from modulated_phrases()


def modulated_phrases():
    """Cross several register and envelope boundaries in each patch."""
    rng = random.Random(21)
    draw = rng.randrange
    for t in range(10):
        patch = []
        for i in range(0, 16, 4):
            patch.extend((a+i, draw(256)) for a in range(48, 144, 16))
            patch.extend([(0x40+i, draw(32)), (0x50+i, 31), (0x80+i, 0x3c)])
        patch.extend([(0xb0, draw(64)), (0x22, 8+t%8), (0xb4, 0xf0+t%8)])
        for _ in range(5):
            patch.extend([(0xa4, draw(64)), (0xa0, draw(256)), (0x28, 240),
                          (-1, 3500), (0x28, 0), (-1, 150)])
        yield 2612, f"phrase{t}", patch
    for model in (3812, 262):
        for t in range(10):
            patch = [(1, 32)] if model == 3812 else [(0x105, 1)]
            for i in (0, 3):
                patch.extend([(0x20+i, draw(256)), (0x40+i, draw(4)*64+draw(32)),
                              (0x60+i, 240+draw(16)), (0x80+i, 0x69), (0xe0+i, draw(8))])
            patch.extend([(0xc0, draw(16)+48), (0xbd, 192)])
            for _ in range(6):
                patch.extend([(0xa0, draw(256)), (0xb0, 32+draw(32)), (-1, 2500),
                              (0xb0, 17), (-1, 150)])
            yield model, f"phrase{t}", patch


def render(exe, model, writes):
    path = exe.with_suffix(".pcm")
    data = "".join(f"{a} {v}\n" for a,v in writes)
    subprocess.run([exe, str(model), path], input=data.encode(), check=True)
    pcm = array.array("h", path.read_bytes())
    if sys.byteorder != "little":
        pcm.byteswap()
    return pcm


def check_masters():
    expected = json.loads(Path(__file__).with_name("fm_masters.json").read_text())
    for key, info in expected.items():
        with wave.open(str(ROOT/"build/zoo2-pcm"/(key+".wav"))) as w:
            data = w.readframes(w.getnframes())
            if w.getnframes() != info["frames"] or hashlib.sha256(data).hexdigest() != info["sha256"]:
                raise SystemExit(f"{key}: master differs from reference")
            print(f"{info['title']}: {w.getnframes()} identical frames")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--masters", action="store_true", help="compare six already rendered Zoo WAVs")
    parser.add_argument("reference", type=Path, nargs="?", help="previous ChipAgent source tree")
    args = parser.parse_args()
    if args.masters:
        return check_masters()
    if not args.reference:
        parser.error("provide a previous source tree or --masters")
    ref = compile_probe(args.reference.resolve(), "ref")
    new = compile_probe(ROOT, "new")
    count = exact = 0
    for model, name, writes in traces():
        a, b = (render(exe, model, writes) for exe in (ref, new))
        assert len(a) == len(b) and any(a), (model, name)
        count += 1
        exact += a == b
        rms = lambda x: math.sqrt(sum(y*y for y in x)/len(x))
        delta = 20 * math.log10(max(rms(b),1e-9)/rms(a))
        err = max(abs(x-y) for x,y in zip(a,b))
        print(f"{model:4} {name:12} max error {err:5}   RMS {delta:+6.2f} dB")
    print(f"Bit-identical PCM: {exact}/{count}")
    if exact != count:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
