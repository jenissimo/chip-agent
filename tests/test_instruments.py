import unittest

from pmusic.compiler import CELL, HEADER, MAGIC_PATCHES, compile_text
from pmusic.inspect_score import describe
from pmusic.score import decode


SOURCE = """tempo 131
rows 4
instrument pluck 10
step 2 triangle 12 100
step 5 pulse 0 65
loop 2
release 3
step 3 triangle -7 30
end
voice lead @pluck 90
pattern A
lead C4 . D4 -
end
play A
sfx coin @pluck 80 4 50
C5 . -
end
"""


class InstrumentTests(unittest.TestCase):
    def test_pm02_layout_and_shared_patch(self):
        data = compile_text(SOURCE)
        self.assertEqual(HEADER.unpack_from(data), (MAGIC_PATCHES, 131, 4, 1, 1, 1, 1, 1))
        self.assertEqual(CELL.unpack_from(data, 14), (60, 128, 90, 100))
        score = decode(data)
        self.assertEqual(score.patches, (bytes((10, 3, 1, 2, 2, 1, 12, 100, 5, 0, 0, 65,
                                                 3, 1, 249, 30)),))
        # The shared patch is referenced by both musical and SFX cells.
        self.assertEqual(CELL.unpack_from(score.effects[0][4]), (72, 128, 80, 100))

    def test_inspector_keeps_source_positions_and_patch_notes(self):
        data = compile_text(SOURCE)
        info = describe(data, SOURCE)
        self.assertEqual(info["instruments"], [{
            "name": "pluck", "line": 3, "tick_ms": 10,
            "steps": [
                {"index": 1, "ticks": 2, "wave": "triangle", "transpose": 12,
                 "level": 100, "line": 4},
                {"index": 2, "ticks": 5, "wave": "pulse", "transpose": 0,
                 "level": 65, "line": 5},
                {"index": 3, "ticks": 3, "wave": "triangle", "transpose": -7,
                 "level": 30, "line": 8},
            ], "loop": 2, "release": 3,
        }])
        self.assertEqual(info["notes"][0]["instrument"], "pluck")
        self.assertEqual(describe(data)["instruments"][0]["name"], "i1")

    def test_pm01_bytes_and_description_stay_unchanged(self):
        old = "voice lead triangle 80\npattern A\nlead C4 . -\nend\nplay A"
        data = compile_text(old)
        self.assertEqual(data[:4], b"PM01")
        self.assertEqual(data[11], 0)
        self.assertEqual(decode(data).patches, ())
        self.assertEqual(describe(data, old)["instruments"], [])

    def test_rejects_dsl_order_and_table_rules(self):
        cases = [
            ("voice a @x 50", "must be declared before use"),
            ("instrument a 10\nloop 2\nstep 1 pulse 0 1\nend\nsfx x @a 1 1 1\nC4\nend", "loop"),
            ("instrument a 10\nstep 1 pulse 0 1\nrelease 1\nend\nsfx x @a 1 1 1\nC4\nend", "non-first"),
            ("instrument a 10\nstep 1 pulse 0 1\nrelease 2\nloop 2\nstep 1 pulse 0 1\nend\nsfx x @a 1 1 1\nC4\nend", "precede"),
            ("voice a pulse 1\ninstrument b 1\nstep 1 pulse 0 1\nend", "before voices"),
            ("instrument a 1\nstep 1 pulse 97 1\nend\nsfx x @a 1 1 1\nC4\nend", "transpose"),
        ]
        for source, message in cases:
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                compile_text(source)

    def test_rejects_corrupt_patch_and_patch_references(self):
        data = bytearray(compile_text(SOURCE))
        patch = len(data) - 16
        data[patch + 6] = 97  # signed transpose is out of range
        with self.assertRaisesRegex(ValueError, "patch step"):
            decode(data)
        data = bytearray(compile_text(SOURCE))
        data[15] = 129  # first music note refers to missing patch #2
        with self.assertRaisesRegex(ValueError, "cell"):
            decode(data)
        data = bytearray(compile_text(SOURCE))
        data[11] = 33
        with self.assertRaisesRegex(ValueError, "patch count"):
            decode(data)


if __name__ == "__main__":
    unittest.main()
