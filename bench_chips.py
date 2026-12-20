"""Time long register streams with host overhead, including active chip voices."""
import argparse
from time import perf_counter
from statistics import median

from pmusic.chipstream import library, stream
from pmusic.host import LIB


def genesis():
    writes = []
    for i in range(6):
        bank = i // 3 * 256
        ch = bank + i % 3
        for slot in (0, 4, 8, 12):
            for reg, value in ((0x30, 1+slot//4), (0x40, 25), (0x50, 31),
                               (0x60, 0), (0x70, 0), (0x80, 15)):
                writes.append((ch + reg + slot, value))
        writes.extend([(ch + 0xb0, 0x38 + i), (ch + 0xb4, 0xf7), (ch + 0xa4, 0x1c),
                       (ch + 0xa0, i*41), (0x28, 0xf0 + i + (i >= 3))])
    for value in (0x8e, 7, 0x98, 0xa4, 9, 0xb8, 0xc1, 11, 0xd8, 0xe6, 0xf8):
        writes.append((512, value))
    return 53693175000//7, 2612, writes


def sid():
    writes = [(21, 5), (22, 80), (23, 0xa7), (24, 0x7b)]
    for i, ctrl in enumerate((0x17, 0x21, 0x81)):
        writes.extend((7*i+j, v) for j, v in enumerate((0x80, 12+i*3, 0, 8, ctrl, 0, 0xf0)))
    return 985248401, 8580, writes


def nes():
    return 1789773000, 203, [
        (0x4015, 15), (0x4000, 0xb7), (0x4002, 253), (0x4003, 8),
        (0x4004, 0x76), (0x4006, 120), (0x4007, 8), (0x4008, 0xff),
        (0x400a, 253), (0x400b, 8), (0x400c, 0x34), (0x400e, 1),
        (0x400f, 8), (0x4010, 0x4f), (0x4012, 0), (0x4013, 1), (0x4015, 31)]


def opl(model):
    writes = [(0x105, 1)] if model == 262 else [(1, 32)]
    for i in range(18 if model == 262 else 9):
        bank = i // 9 * 256
        ch = i % 9
        for side in (0, 3):
            slot = bank + (ch//3)*8 + ch%3 + side
            for reg, val in ((0x20, 0x21), (0x40, 24), (0x60, 0xf0), (0x80, 0x09)):
                writes.append((slot+reg, val))
        writes.extend([(bank+ch+0xc0, 0x34), (bank+ch+0xa0, i*13), (bank+ch+0xb0, 0x32)])
    return (14318180000 if model == 262 else 3579545000), model, writes


if __name__ == "__main__":
    devices = {"sid": sid, "genesis": genesis, "nes": nes, "opl2": lambda: opl(3812), "opl3": lambda: opl(262)}
    parser = argparse.ArgumentParser()
    parser.add_argument("device", choices=devices)
    parser.add_argument("--seconds", type=int, default=10)
    args = parser.parse_args()
    clock, model, registers = devices[args.device]()
    device = "opl" if args.device.startswith("opl") else args.device
    size = library(device).pm_stream_size()
    samples = []
    for _ in range(3):
        start = perf_counter()
        frames = 0
        for block in stream(iter([(0, registers)]), 48000, clock, model, 0, args.seconds*48000, 128):
            if not frames:
                assert any(block)
            frames += len(block)//4
        samples.append(perf_counter() - start)
        assert frames == args.seconds*48000
    elapsed = median(samples)
    print(f"{args.device} {LIB.with_stem('pm_' + device).stat().st_size} B library, "
          f"{size} B caller storage, {elapsed*1000:.1f} ms / {args.seconds} s, "
          f"{elapsed*128e6/frames:.2f} us per block, {args.seconds/elapsed:.1f}x")
