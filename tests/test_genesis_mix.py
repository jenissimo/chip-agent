"""Exercise both chip clocks through the same C ABI used by live and bake."""
from array import array
from math import hypot, sin, cos, tau
import unittest

from pmusic.chipstream import stream

CLOCK = 53693175000 // 7


def render(writes, mute=0, block=1024, frames=48000):
    return b"".join(stream(iter(writes), 48000, CLOCK, 2612, mute, frames, block))


def spectrum(samples, hz):
    angle = tau * hz / 48000
    return 2 * hypot(*(sum(x * fn(i * angle) for i, x in enumerate(samples))
                       for fn in (sin, cos))) / len(samples)


def fm_tone(fnum=1083):
    # Algorithm 7, one audible operator, hardware pan L.
    return [(0xb0, 7), (0xb4, 0x80), (0x30, 1), (0x40, 0), (0x50, 31),
            (0x60, 0), (0x70, 0), (0x80, 15), (0xa4, 32 | (fnum >> 8)),
            (0xa0, fnum & 255), (0x28, 0x10)]


class GenesisMixTests(unittest.TestCase):
    def test_clock_mix_and_mute(self):
        # PSG1 divisor 127 gives about 881 Hz from the master clock.
        writes = [(0, fm_tone() + [(512, v) for v in (0x8f, 7, 0x90)])]
        pcm = render(writes)
        l, r = array("h", pcm)[::2], array("h", pcm)[1::2]
        self.assertLess(max(map(abs, l)), 7000)
        self.assertGreater(spectrum(l, 440), 2000)
        self.assertLess(spectrum(r, 440), 10)
        self.assertGreater(spectrum(r, 881), 1000)
        self.assertEqual(pcm, render(writes, block=127))
        self.assertFalse(any(render(writes, 65)))
        self.assertEqual(array("h", render(writes, 1))[1::2], r)
        self.assertFalse(any(array("h", render(writes, 64))[1::2]))

    def test_dac_event_and_silence(self):
        writes = [(100, [(0x1b6, 0xc0), (0x2a, 255), (0x2b, 128)]),
                  (200, [(0x2a, 0)]), (300, [(0x2b, 0)])]
        audio = array("h", render(writes, frames=5000))[::2]
        self.assertFalse(any(audio[:100]))
        self.assertGreater(min(audio[110:200]), 1000)
        self.assertLess(max(audio[210:300]), -1000)
        self.assertLess(max(map(abs, audio[-200:])), 2)
        self.assertFalse(any(render(writes, 32, frames=500)))


    def test_retrigger_and_real_score(self):
        from pmusic.devices import chunks, parse, schedule
        from pmusic.host import ROOT
        from itertools import islice
        score = parse((ROOT / "examples/overpass.pmc").read_text(encoding="utf-8"))
        pairs = list(islice(schedule(score, 48000, 4, []), 2))
        self.assertEqual([f for f, _ in pairs], [0, 48])
        self.assertIn((0x28, 0), pairs[0][1])
        self.assertIn((0x28, 240), pairs[1][1])
        def take(block, mask):
            return b"".join(chunks(score, 48000, 4, [(15301, "shift")], mask, 360333, block))
        self.assertEqual(take(127, 511), take(1024, 511))
        self.assertFalse(any(take(1024, 0)))
        solo = array("h", take(512, 1 << 7))[::2]
        # Each kick should have a new attack, including after the loop.
        for frame in (0, 16364, 32728, 349091):
            self.assertGreater(max(map(abs, solo[frame:frame+1500])), 1200)
