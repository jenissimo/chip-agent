import struct
import unittest

from pmusic.compiler import CELL, HEADER, compile_text


class CompilerTests(unittest.TestCase):
    def test_compiles_patterns_probability_variation_and_sfx(self) -> None:
        data = compile_text("""
            tempo 140
            rows 4
            voice lead triangle 80
            voice bass pulse 60
            pattern A
              lead C4 . D4?25 -
              bass C2 . . .
            end
            pattern B
              lead E4 . . .
            end
            play A A|B
            sfx coin pulse 90 4 30
              C6 E6 G6 -
            end
        """)
        self.assertEqual(HEADER.unpack_from(data), (b"PM01", 140, 4, 2, 1, 2, 2, 0))
        self.assertEqual(data[12:16], bytes((0, 0, 0, 1)))
        # First pattern, lead cells: C4 triangle 80 100, sustain, D4 with 25%, off.
        self.assertEqual(CELL.unpack_from(data, 16), (60, 1, 80, 100))
        self.assertEqual(CELL.unpack_from(data, 16 + 8), (62, 1, 80, 25))
        sfx_offset = 16 + 2 * 2 * 4 * CELL.size
        self.assertEqual(data[sfx_offset:sfx_offset + 5], b"coin\0")
        self.assertEqual(data[sfx_offset + 16:sfx_offset + 19], bytes((4, 30, 4)))

    def test_sfx_only_uses_a_silent_music_program(self) -> None:
        data = compile_text("""
            sfx boom noise 100 9 40
              C2 . -
            end
        """)
        self.assertEqual(HEADER.unpack_from(data), (b"PM01", 120, 1, 1, 1, 1, 1, 0))
        self.assertEqual(data[12:14], b"\0\0")

    def test_rejects_rows_after_a_pattern_to_prevent_truncation(self) -> None:
        with self.assertRaisesRegex(ValueError, r"line 6: rows must be declared"):
            compile_text("""
                voice lead saw 90
                pattern A
                  lead C4 . . . . . . .
                end
                rows 4
            """)

    def test_rejects_empty_song_and_at_sign_in_sfx_id(self) -> None:
        with self.assertRaisesRegex(ValueError, "song has no patterns or SFX"):
            compile_text("voice lead saw 90")
        with self.assertRaisesRegex(ValueError, "SFX id"):
            compile_text("""
                sfx ui@coin pulse 80 1 20
                  C5
                end
            """)

    def test_reports_source_line_for_invalid_content(self) -> None:
        with self.assertRaisesRegex(ValueError, r"line 3: unknown wave"):
            compile_text("""
                voice lead triangle 80
                voice bass nope 80
            """)

    def test_rejects_unknown_play_pattern(self) -> None:
        with self.assertRaisesRegex(ValueError, r"line 6: play references"):
            compile_text("""
                voice lead saw 90
                pattern A
                  lead C4
                end
                play B
            """)


if __name__ == "__main__":
    unittest.main()
