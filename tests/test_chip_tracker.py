from pathlib import Path
import unittest
from itertools import islice

from pmusic.sid import Sid
from pmusic.timeline import rows, effects
from pmusic.freeze import freeze
from pmusic.score import decode

SOURCE = (Path(__file__).resolve().parents[1] / "examples/breakwater.pmc").read_text(encoding="utf8")


class TestChipTracker(unittest.TestCase):
    def test_registers(self):
        song = Sid(SOURCE)
        for hz in (22050, 44100, 48000):
            plan = song.plan(hz, 41, [])
            self.assertEqual(next(plan), (0, [(24, 15)]))
            at, writes = next(plan)
            self.assertEqual(at, 0)
            regs = dict(writes)
            self.assertEqual(regs[0] + regs[1]*256, 1250)
            self.assertEqual(regs[4], 33)
            self.assertEqual(regs[11], 65)
            self.assertEqual(regs[21] + regs[22]*8, 155)
            self.assertEqual(next(plan)[0], (hz+7)//8)
        self.assertNotEqual(song.pitch[69], Sid(SOURCE.replace("pal", "ntsc")).pitch[69])

    def test_seed_order_and_grid(self):
        song = Sid(SOURCE.replace("120\nrows", "137\nrows").replace("swell crest", "swell|home crest"))
        frozen = decode(freeze(song.data, 19))
        a = list(islice(rows(song.score, 44100, 19), 64))
        b = list(islice(rows(frozen, 44100, 1), 64))
        self.assertEqual(a, b)
        self.assertEqual(a[-1][0], (63*15*44100+136)//137)

    def test_effect_steals_channel(self):
        s = Sid(SOURCE)
        events = [(10, "buoy"), (40, "buoy")]
        seq = list(effects(s.score, 44100, 3, events))
        self.assertEqual(len(seq), 7)
        self.assertEqual(seq[-1], (15886, None, None))
        plan = dict(islice(s.plan(44100, 3, events), 12))
        self.assertEqual(dict(plan[10])[18], 17)
        self.assertNotIn(18, dict(plan[11025]))

    def test_validation(self):
        for extra in ("filter 65 0 0 0 0 0", "filter 1 0 0 0 0 0",
                      "sid spray 0 0 0 0 0 0", "sid absent 0 0 0 0 0 0",
                      "chip sid 6581 ntsc", "filter -1 1 1 1 1 1"):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                Sid(SOURCE + "\n" + extra)
        with self.assertRaisesRegex(ValueError, "frequency"):
            Sid(SOURCE.replace("D6", "C8"))

    def test_level_and_pitch(self):
        from math import sin, cos, tau, hypot
        from array import array
        song = Sid("chip sid 8580 pal\ntempo 120\nrows 16\nvoice lead saw 100\n"
                   "sid lead 2048 0 0 15 0 0\npattern a\nlead A4\nend\nplay a")
        mono = array('h', b''.join(song.chunks(48000, 1, [], 511, 60000)))[-96000::2]
        def amplitude(freq):
            angle = tau * freq / 48000
            return hypot(*(sum(x * fn(i * angle) for i, x in enumerate(mono))
                           for fn in (cos, sin))) / 24000
        self.assertGreater(amplitude(440), 4900)
        self.assertGreater(amplitude(440), 20 * amplitude(442))
        self.assertLess(abs(sum(mono) / len(mono)), 2)

    def test_audio_stream(self):
        for model in ("6581", "8580"):
            s = Sid(SOURCE.replace("8580", model))
            def play(block, mask=511):
                return b"".join(s.chunks(44100, 3, [(5177, "buoy")], mask, 352801, block))
            pcm = play(1024)
            self.assertEqual(len(pcm), 4*352801)
            self.assertTrue(any(pcm))
            self.assertEqual(pcm, play(127))
            self.assertFalse(any(play(512, 0)))
