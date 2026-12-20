import math
import struct
import unittest

from pmusic.analysis import analyze


def pcm(*frames):
    return struct.pack("<" + "hh" * len(frames), *(sample for frame in frames for sample in frame))


class AnalysisTests(unittest.TestCase):
    def test_empty_stream(self):
        report = analyze(iter(()), 44100)
        self.assertEqual(report, {
            "frames": 0, "peak_dbfs": None, "rms_dbfs": None,
            "dc": (0.0, 0.0), "clipped_frames": 0,
            "peak_frame": None, "silent_frames": 0,
        })

    def test_silence_has_null_levels(self):
        report = analyze([pcm((0, 0), (0, 0))], 44100)
        self.assertEqual(report["frames"], 2)
        self.assertIsNone(report["peak_dbfs"])
        self.assertIsNone(report["rms_dbfs"])
        self.assertEqual(report["silent_frames"], 2)
        self.assertIsNone(report["peak_frame"])

    def test_constant_and_asymmetric_dc(self):
        report = analyze([pcm((16384, -8192), (16384, -8192))], 48000)
        self.assertEqual(report["peak_frame"], 0)
        self.assertAlmostEqual(report["peak_dbfs"], -6.0206, places=3)
        self.assertAlmostEqual(report["rms_dbfs"], -8.0618, places=3)
        self.assertEqual(report["dc"], (0.5, -0.25))

    def test_clipping_counts_frame_once_for_both_boundaries(self):
        report = analyze([pcm((32767, -32768), (32767, 0), (0, -32768), (1, -1))], 22050)
        self.assertEqual(report["clipped_frames"], 3)
        self.assertEqual(report["peak_frame"], 0)
        self.assertEqual(report["peak_dbfs"], 0.0)

    def test_chunking_does_not_change_result(self):
        audio = pcm((0, 0), (100, -200), (300, 400), (-32768, 1), (0, 0))
        self.assertEqual(analyze([audio], 44100), analyze([audio[:8], audio[8:12], audio[12:]], 44100))

    def test_rejects_incomplete_frame_and_invalid_rate(self):
        with self.assertRaisesRegex(ValueError, "incomplete"):
            analyze([b"\x00\x00\x00"], 44100)
        for rate in (0, -1, 44.1, True):
            with self.assertRaisesRegex(ValueError, "rate"):
                analyze([], rate)


if __name__ == "__main__":
    unittest.main()
