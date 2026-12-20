"""Cross-format and audible instrument behavior, independent of native fields."""
import math
import unittest

from pmusic.__main__ import load
from pmusic.compiler import compile_text
from pmusic.freeze import freeze
from pmusic.gbm import export
from pmusic.host import Player, ROOT
from pmusic.inspect_score import describe


def left(player, frames):
    return memoryview(b"".join(player.chunks(frames, block=131))).cast("h")[::2]


def component(samples, rate, hz):
    angle = 2 * math.pi * hz / rate
    a = sum(v * math.cos(i * angle) for i, v in enumerate(samples))
    b = sum(v * math.sin(i * angle) for i, v in enumerate(samples))
    return math.hypot(a, b) * 2 / len(samples)


class PatchAudio(unittest.TestCase):
    def test_tuning_and_levels(self):
        data = compile_text("""instrument pluck 10
step 10 triangle 12 100
step 10 triangle 0 50
step 10 triangle -12 25
end
voice lead @pluck 100
pattern A
lead A4
end""")
        for rate in (22050, 44100, 48000):
            samples = left(Player(data, rate), rate // 2)
            for step, hz in enumerate((880, 440, 220)):
                start = step * rate // 10 + rate // 50
                window = samples[start:start + rate // 16]
                fundamental = component(window, rate, hz)
                self.assertAlmostEqual(fundamental, 2650 / 2**step, delta=85)
                self.assertLess(component(window, rate, hz * 2), .08 * fundamental)

    def test_release_can_rise_from_silence(self):
        data = compile_text("""instrument delayed 10
step 1 triangle 0 0
release 2
step 2 triangle 0 0
step 4 triangle 0 100
end
sfx bell @delayed 80 5 10
A4
end""")
        p = Player(data, 44100)
        p.trigger("bell")
        samples = left(p, 4410)
        self.assertFalse(any(samples[:1323]))
        self.assertGreater(max(samples[1323:3087]), 2000)
        self.assertFalse(any(samples[-500:]))

    def test_patch_live_bake_and_freeze(self):
        data = load(ROOT / "examples/glass.pm")
        self.assertEqual(data[:4], b"PM02")
        fixed = freeze(data, 41)
        def play(blob, seed, size):
            return b"".join(Player(blob, 22050, seed).chunks(220500, [(12345, "pearl")], size))
        self.assertEqual(play(fixed, 900, 97), play(data, 41, 2048))
        for target in ("dmg", "playdate"):
            with self.assertRaisesRegex(ValueError, "PM02"):
                export(fixed, describe(fixed), target, allow_lossy=True)

    def test_truncated_or_bad_table(self):
        data = load(ROOT / "examples/glass.pm")
        for blob in (data[:-1], data + b"x", data[:-2] + bytes((97, 10))):
            with self.assertRaises(ValueError):
                Player(blob)
            with self.assertRaises(ValueError):
                describe(blob)
