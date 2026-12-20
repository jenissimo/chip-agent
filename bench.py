"""Measure steady-state callback throughput, including Python host overhead."""
from statistics import median
import sys
from time import perf_counter

from pmusic.compiler import compile_text
from pmusic.host import Player

source = ["tempo 300", "rows 1"]
waves = ["pulse", "saw", "triangle", "noise"]
source += [f"voice v{i} {waves[i%4]} 80" for i in range(8)]
source += ["pattern A"] + [f"v{i} A{i}" for i in range(8)] + ["end"]
source += ["sfx fx triangle 40 5 255", "A4 " * 64, "end"]
if "--patches" in sys.argv:
    source = ["instrument test 5", "step 1 triangle 12 75", "step 1 pulse 0 100",
              "loop 1", "end", *source]
    for i, line in enumerate(source):
        if line.startswith(("voice ", "sfx ")):
            words = line.split()
            words[2] = "@test"
            source[i] = " ".join(words)
data = compile_text("\n".join(source))
samples = []
for _ in range(5):
    player = Player(data, 48000)
    player.trigger("fx")
    player.trigger("fx")
    start = perf_counter()
    for _chunk in player.chunks(480000, block=128):
        pass
    samples.append(perf_counter() - start)
print(f"state {len(player.state)} B, score {len(data)} B, 8+2 voices, 128 frames, 48 kHz")
print(f"10 s audio in {median(samples):.4f} s median, {10 / median(samples):.1f}x realtime")
