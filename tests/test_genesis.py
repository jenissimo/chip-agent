from itertools import islice
from pathlib import Path
import unittest

from pmusic.genesis import Genesis


ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "examples" / "overpass.pmc").read_text(encoding="utf-8")


class GenesisTests(unittest.TestCase):
    def setUp(self):
        self.song = Genesis(SOURCE)

    def test_clock_pitch_and_source_map(self):
        self.assertEqual(self.song.model, 2612)
        self.assertEqual(self.song.clock, 7_670_453_571)
        self.assertEqual(self.song._frequency(69), (4, 1083))
        self.assertNotEqual(self.song._frequency(69), Genesis(SOURCE.replace("ntsc", "pal", 1))._frequency(69))
        self.assertEqual(self.song.source_map.voices[0], "bass")
        self.assertGreater(self.song.source_map.lines[0, 0], 0)

    def test_plan_banks_configuration_and_rows(self):
        plan = list(islice(self.song.plan(44100, 19, []), 5))
        self.assertEqual([frame for frame, _ in plan], [0, 5012, 10023, 15035, 20046])
        first = dict(plan[0][1])
        self.assertEqual(first[0x22], 0x0b)
        self.assertEqual(first[0xa0], 86)      # FM1 low f-number for E2
        self.assertIn(0x1a1, first)            # FM4 lives in bank 1
        self.assertEqual(first[0x200] & 0x80, 0x80)
        # Repeated patch use leaves configuration alone. Only carrier TL and
        # frequency/key writes are needed for the next attack.
        self.assertFalse(any(0x30 <= addr <= 0x3f for addr, _ in plan[2][1]))
        quiet = Genesis("""chip genesis ntsc
tempo 120
rows 4
route tone fm1
voice tone saw 80
pattern p
tone C4 . . .
end
play p
""")
        quiet_rows = list(islice(quiet.plan(44100, 1, []), 4))
        self.assertEqual([writes for _, writes in quiet_rows[1:]], [[], [], []])

    def test_masks_and_sfx_lifecycle(self):
        muted = list(islice(self.song.plan(44100, 3, [], 0), 4))
        self.assertEqual(muted[0], (0, [(0x22, 0x0b)]))
        self.assertTrue(all(not writes for _, writes in muted[1:]))
        no_sfx = dict(islice(self.song.plan(44100, 3, [(100, "shift")], 255), 4))
        self.assertNotIn(100, no_sfx)
        with_sfx = dict(islice(self.song.plan(44100, 3, [(100, "shift")], 511), 5))
        self.assertIn(100, with_sfx)
        self.assertTrue(any(addr == 0x1a2 for addr, _ in with_sfx[100]))
        # The fifth SFX cell is note-off. It must turn FM6 off and restore
        # its lane for later tracker attacks.
        flattened = [write for writes in with_sfx.values() for write in writes]
        self.assertTrue(any(addr == 0x28 and value == 6 for addr, value in flattened))

    def test_noise_default_and_override(self):
        default = list(islice(self.song.plan(44100, 3, []), 3))[2][1]
        self.assertIn((0x200, 0xe4), default)  # C5 uses the independent high rate.
        periodic = Genesis(SOURCE + "\nnoise hats periodic 3\n")
        overridden = list(islice(periodic.plan(44100, 3, []), 3))[2][1]
        self.assertIn((0x200, 0xe3), overridden)

    def test_validation(self):
        cases = {
            SOURCE.replace("chip genesis ntsc\n", ""): "expected chip",
            SOURCE.replace("route bass fm1", "route bass fm1\nroute bass fm2"): "route syntax",
            SOURCE.replace("route kick fm5", "route kick fm1"): "unique",
            SOURCE.replace("op bass 1 2", "op bass 1 16", 1): "multiply",
            SOURCE.replace("raw 1 0x22 0x0b", "raw 1 0x201 0x0b"): "raw address",
            SOURCE.replace("sfxroute shift fm6", ""): "has no route",
        }
        for text, message in cases.items():
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                Genesis(text)


if __name__ == "__main__":
    unittest.main()
