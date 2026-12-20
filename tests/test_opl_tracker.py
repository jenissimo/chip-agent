from itertools import islice
from pathlib import Path
import unittest

from pmusic.opl import Opl


ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "examples" / "cathedral.pmc").read_text(encoding="utf8")


class OplTrackerTests(unittest.TestCase):
    def setUp(self):
        self.song = Opl(SOURCE)

    def test_pitch_and_plan(self):
        self.assertEqual(self.song.model, 262)
        self.assertEqual(self.song._frequency(69), (4, 580))
        plan = list(islice(self.song.plan(48000, 7, []), 3))
        self.assertEqual(plan[0], (0, [(0x105, 1), (0x104, 4)]))
        self.assertEqual(plan[1][0], 0)
        self.assertTrue(any(address == 0x1B0 for address, _ in plan[1][1]))
        self.assertEqual(plan[2][1], [])

    def test_masks_and_effect(self):
        muted = list(islice(self.song.plan(44100, 1, [], 0), 3))
        self.assertEqual(muted[0], (0, [(0x105, 1), (0x104, 4)]))
        self.assertTrue(all(not values for _, values in muted[1:]))
        effect = dict(islice(self.song.plan(44100, 1, [(123, "seal")], 511), 5))
        self.assertIn(123, effect)
        self.assertTrue(any(address == 0x1B2 for address, _ in effect[123]))

    def test_opl2_wave_enable_and_key_off_pitch(self):
        source = """chip opl2
tempo 120
rows 16
route lead ch1
voice lead saw 100
pattern a
lead A4 - A4
end
play a
"""
        song = Opl(source)
        plan = list(islice(song.plan(48000, 1, []), 4))
        self.assertEqual(plan[0], (0, [(1, 0x20)]))
        off = plan[2][1][0]
        attack = plan[3][1][-1]
        self.assertEqual(off[0], 0xB0)
        self.assertEqual(off[1], attack[1] & 0x1F)

    def test_validation(self):
        cases = {
            SOURCE.replace("chip opl3", "chip opl2")
            .replace("route air ch10", "route air ch9")
            .replace("sfxroute seal ch12", "sfxroute seal ch8"): "four-operator",
            SOURCE.replace("route choir ch3", "route choir ch7"): "four-operator",
            SOURCE.replace("route air ch10", "route air ch1"): "unique",
            SOURCE.replace(
                "op pedal 1 1 28 12 5 6 6 0", "op pedal 1 16 28 12 5 6 6 0"
            ): "multiply",
            SOURCE.replace("sfxroute seal ch12", ""): "has no route",
        }
        for text, message in cases.items():
            with self.subTest(message=message), self.assertRaisesRegex(
                ValueError, message
            ):
                Opl(text)
