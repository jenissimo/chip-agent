from pathlib import Path
import unittest

from pmusic.composition import expand
from pmusic.compiler import compile_text_with_map
from pmusic.score import cell, decode


ROOT = Path(__file__).resolve().parents[1]


def source(body, rows=16):
    return f"key C4 major\nrows {rows}\nvoice lead triangle 80\n{body}\nplay c\n"


class CompositionTests(unittest.TestCase):
    def test_voice_leading_looks_past_next_chord(self):
        text = source("""
composition c
line lead chord I III IV inversion 0 range C3 E4 duration 4
end
""")
        _, score, _ = self.compile(text)
        # C4 E4 F3 would move 15 semitones. C4 E3 F3 moves only 9.
        self.assertEqual([cell(score, 0, 0, i)[0] for i in (0, 4, 8)], [60, 52, 53])

    def compile(self, text, seed=1):
        expanded = expand(text, seed)
        data, mapping = compile_text_with_map(expanded)
        return expanded, decode(data), mapping

    def test_octave_inversion_and_release(self):
        text = source("""
voice extra pulse 20
motif a 1+:1
motif b use a invert
composition c
line lead motif b
line extra off
end
""")
        out, score, _ = self.compile(text)
        self.assertEqual(cell(score, 0, 0, 0)[0], 48)
        self.assertIn("extra - .", out)
        self.assertIn("lead C3", expand(text.replace("motif b use a invert", "motif b use a").replace("motif b\n", "motif b invert\n")))

    def test_scale_accidentals_and_modal_tonic(self):
        text = source("""
key D4 dorian
motif figure 1:1 3:1 #4:1 5+:1
composition c
line lead motif figure
end
""")
        _, score, _ = self.compile(text)
        self.assertEqual([cell(score, 0, 0, row)[0] for row in range(4)], [62, 65, 68, 81])

    def test_nested_motif_inversion_slice_and_rhythm(self):
        text = source("""
motif rise 1:1 3:2 5:1
motif answer use rise invert
composition c
line lead motif answer transpose 2 slice 2 3 stretch 2
end
""")
        expanded, score, _ = self.compile(text)
        # Inverted 3rd is A3, then transposed to B3.  Each duration doubled.
        self.assertEqual(cell(score, 0, 0, 0)[0], 59)
        self.assertEqual(cell(score, 0, 0, 4)[0], 55)
        self.assertEqual(cell(score, 0, 0, 6)[0], 255)
        self.assertIn("generated from composition source line", expanded)

    def test_variant_seed_is_stable(self):
        text = source("""
motif left 1:1
motif right 5:1
motif choice choose left right
composition c
line lead motif choice
end
""")
        a = self.compile(text, 77)[1]
        b = self.compile(text, 77)[1]
        c = self.compile(text, 78)[1]
        self.assertEqual(a.cells, b.cells)
        self.assertNotEqual(cell(a, 0, 0, 0)[0], cell(c, 0, 0, 0)[0])

    def test_chord_voice_leading_and_arpeggio(self):
        text = source("""
voice bass triangle 80
composition c
line lead chord I V7 vi IV inversion 1 range C4 C5 duration 4
line bass arp I V7 inversion 0 range C2 C4 step 1 duration 1
end
""")
        _, score, _ = self.compile(text)
        lead = [cell(score, 0, 0, row)[0] for row in (0, 4, 8, 12)]
        self.assertTrue(all(60 <= note <= 72 for note in lead))
        self.assertLessEqual(sum(abs(right - left) for left, right in zip(lead, lead[1:])), 12)
        bass = [cell(score, 0, 1, row)[0] for row in range(7)]
        self.assertEqual(bass[:3], [48, 52, 55])
        self.assertEqual(bass[3:7], [55, 59, 50, 53])

    def test_cycles_limits_ranges_and_source_map(self):
        cycle = source("""
motif a use b
motif b use a
composition c
line lead motif a
end
""")
        with self.assertRaisesRegex(ValueError, "motif cycle"):
            expand(cycle)
        overlong = source("""
motif a 1:16 1:16
composition c
line lead motif a stretch 3
end
""")
        with self.assertRaisesRegex(ValueError, "more than 16 rows"):
            expand(overlong)
        out = expand((ROOT / "examples/compass.pma").read_text(encoding="utf8"), 41)
        self.assertIn("pattern shore\nlead F4 . Ab4", out)
        data, mapping = compile_text_with_map(out)
        self.assertEqual(data[:4], b"PM01")
        self.assertEqual(mapping.patterns, ("shore", "compass"))
        self.assertEqual(mapping.pattern_lines[1], 22)
        self.assertEqual(mapping.lines[(1, 0)], 23)


if __name__ == "__main__":
    unittest.main()
