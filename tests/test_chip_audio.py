from array import array
from math import tau, sin, cos, hypot
from pathlib import Path
import unittest
from pmusic.devices import parse, chunks

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class ChipAudioTests(unittest.TestCase):
    def test_pitch(self):
        for setup in ("chip opl2\nroute lead ch1", "chip opl3\nroute lead ch12",
                      "chip nes ntsc\napu lead pulse1 2"):
            with self.subTest(setup=setup):
                song = parse(setup + "\ntempo 120\nrows 16\nvoice lead pulse 90\npattern a\nlead A4\nend\nplay a")
                wave = array("h", b"".join(chunks(song, 48000, 1, [], 511, 24100)))[200::2]
                def level(f):
                    return hypot(*(sum(x * fn(i*tau*f/48000) for i,x in enumerate(wave))
                                   for fn in (cos, sin))) / 12000
                self.assertGreater(level(440), 50)
                self.assertGreater(level(440), 3*level(450))

    def test_cathedral(self):
        for example in ("cathedral", "cathedral2"):
            song = parse((EXAMPLES / (example + ".pmc")).read_text(encoding="utf8"))
            def take(block, mask=511):
                return b"".join(chunks(song, 44100, 1, [(13107, "seal")], mask, 463127, block))
            pcm = take(127)
            self.assertEqual(pcm, take(1024))
            self.assertTrue(any(pcm))
            self.assertFalse(any(take(1024, 0)))
            bell = array("h", take(1024, 4))
            self.assertTrue(any(bell[1::2]))
            if song.model == 262:
                self.assertFalse(any(bell[::2]))
            else:
                self.assertEqual(bell[::2], bell[1::2])
