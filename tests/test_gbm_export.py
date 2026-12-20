import json
import base64
import os
import sys
from pathlib import Path
import subprocess
import tempfile
import unittest
import wave

from pmusic.gbm_core.encoder import encode_song, sfx_names
from pmusic.compiler import compile_text
from pmusic.gbm import export
from pmusic.inspect_score import describe


ROOT = Path(__file__).resolve().parents[1]


def compiled(name):
    source = (ROOT / "examples" / name).read_text(encoding="utf-8")
    data = compile_text(source)
    return data, describe(data, source)


class GbmExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        subprocess.run([sys.executable, "pmusic/gbm_core/build.py"], cwd=ROOT, check=True)
        cls.renderer = ROOT / "build" / ("gbm-render.exe" if os.name == "nt" else "gbm-render")

    def render(self, blob, *args):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            gbm, wav = root / "score.gbm", root / "score.wav"
            gbm.write_bytes(blob)
            subprocess.run([self.renderer, gbm, wav, *args], cwd=ROOT, check=True)
            with wave.open(str(wav)) as output:
                return output.readframes(output.getnframes())

    def test_portable_targets_render_music_and_named_effect(self):
        data, info = compiled("portable.pm")
        for target, version in (("dmg", 1), ("playdate", 2)):
            blob, report = export(data, info, target, allow_lossy=True)
            self.assertEqual(blob[:3], b"GB" + bytes((version,)))
            self.assertEqual(sfx_names(blob), ["coin"])
            self.assertEqual(report["mapping"][0]["output"], 0)
            self.assertTrue(any(self.render(blob, "--seconds", "1")))
            self.assertTrue(any(self.render(blob, "--sfx", "0", "--seconds", "1")))

    def test_loss_needs_opt_in_and_is_reported(self):
        data, info = compiled("portable.pm")
        with self.assertRaisesRegex(ValueError, "allow_lossy"):
            export(data, info, "dmg")
        _, report = export(data, info, "dmg", allow_lossy=True)
        self.assertTrue(any(item["kind"] == "tempo" for item in report["losses"]))
        self.assertTrue(any(item["kind"] == "level" for item in report["losses"]))

    def test_impossible_profile_and_choice_are_never_dropped(self):
        source = """voice a triangle 60
voice b triangle 60
pattern A
a C4
b C4
end
play A
"""
        data = compile_text(source)
        info = describe(data, source)
        with self.assertRaisesRegex(ValueError, "only 1 triangle"):
            export(data, info, "dmg", allow_lossy=True)
        source = """voice a pulse 60
pattern A
a C4
end
pattern B
a D4
end
play A|B
"""
        data = compile_text(source)
        with self.assertRaisesRegex(ValueError, "explicit freeze"):
            export(data, describe(data, source), "playdate", allow_lossy=True)

    def test_dmg_hardware_lanes_keep_their_real_positions(self):
        source = """voice triangle triangle 60
pattern A
triangle C3
end
play A
"""
        data = compile_text(source)
        _, report = export(data, describe(data, source), "dmg", allow_lossy=True)
        self.assertEqual(report["mapping"][0]["output"], 2)
        source = source.replace("triangle C3", "triangle C3?50")
        data = compile_text(source)
        with self.assertRaisesRegex(ValueError, "freeze-seed"):
            export(data, describe(data, source), "dmg", allow_lossy=True)

    def test_empty_lane_rle_budget(self):
        source = "tempo 100\nrows 16\nvoice a pulse 100\npattern A\na " + ". "*16 + "\nend\nplay A\n"
        data = compile_text(source)
        _, report = export(data, describe(data, source), "playdate", allow_lossy=True)
        self.assertEqual(report["compression"], dict(patterns_saved=0, music_cell_bytes=64,
                         stream_before_rle=16, stream_after_rle=1, shared_stream_bytes=1))

    def test_stream_sharing_and_literal_rows_preserve_pcm(self):
        from unittest.mock import patch
        source = """tempo 100
rows 8
voice a pulse 80
voice b pulse 80
pattern A
a C4 . . . . . . -
b C4 . . . . . . -
end
play A
"""
        data = compile_text(source)
        with patch("pmusic.gbm.encode_song", wraps=encode_song) as capture:
            packed, _ = export(data, describe(data, source), "playdate", allow_lossy=True)
        song, = capture.call_args.args
        rle = encode_song(song, names=True, share_streams=False)
        literal = encode_song(song, names=True, share_streams=False, rle=False)
        self.assertLess(len(packed), len(rle))
        self.assertLess(len(rle), len(literal))
        pcm = self.render(packed, "--seconds", "3")
        self.assertTrue(any(pcm))
        for other in (literal, rle):
            self.assertEqual(pcm, self.render(other, "--seconds", "3"))

    def test_deduplicates_equal_channel_patterns(self):
        source = """tempo 100
rows 2
voice a pulse 100
pattern A
a C4 -
end
pattern B
a C4 -
end
play A B
"""
        data = compile_text(source)
        _, report = export(data, describe(data, source), "playdate", allow_lossy=True)
        self.assertEqual(report["output_patterns"], 1)
        self.assertEqual(report["compression"]["patterns_saved"], 1)

    def test_mismatched_info_is_rejected_and_midi_c1_is_zero(self):
        source = """tempo 100
voice a pulse 100
pattern A
a C1
end
play A
"""
        data = compile_text(source)
        with self.assertRaisesRegex(ValueError, "info"):
            export(data, {}, "playdate", allow_lossy=True)
        blob, _ = export(data, describe(data, source), "playdate", allow_lossy=True)
        def word(at):
            return int.from_bytes(blob[at:at+2], "little")
        pattern = word(word(word(10)))
        self.assertEqual(blob[pattern:pattern+2], bytes((0xc0, 0)))

    def test_vendored_encoder_reencodes_json(self):
        project = json.loads((ROOT / "pmusic/gbm_core/fixtures/reencode.gbm.json").read_text())
        expected = base64.b64decode("R0ICBAEAAAEaABwAIgAyADIAMgA2ADYA/wEAACAAIgA2AACAAADAAAAAAAAAAAAAAAA0AAEGwCSAYIA=")
        self.assertEqual(encode_song(project), expected)
