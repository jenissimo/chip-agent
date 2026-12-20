import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import wave

from pmusic.host import ROOT


def run(*args):
    return subprocess.check_output([sys.executable, "-m", "pmusic", *args], cwd=ROOT)


def pcm(path):
    with wave.open(str(path)) as f:
        return f.readframes(f.getnframes())


class CommandTests(unittest.TestCase):
    def test_range_and_stems(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            src = d / "round.pm"
            src.write_text("tempo 137\nvoice a triangle 70\npattern A\na D4?55 . G4 -\nend\n"
                           "play A\nsfx hit saw 50 3 180\nC5 .\nend")
            opts = ["--rate", "22050", "--seed", "99", "--sfx", "hit@1.7"]
            run("render", src, d / "all.wav", "--seconds", "4", *opts)
            run("render", src, d / "range.wav", "--bars", "2", *opts)
            start = (240 * 22050 + 136) // 137
            stop = (480 * 22050 + 136) // 137
            self.assertEqual(pcm(d / "range.wav"), pcm(d / "all.wav")[4*start:4*stop])
            run("stems", src, d / "tracks", "--bars", "2", *opts)
            tracks = json.loads((d / "tracks/tracks.json").read_text())
            self.assertEqual([t["name"] for t in tracks], ["a", "SFX"])
            run("render", src, d / "solo.wav", "--solo", "a", "--bars", "2", *opts)
            self.assertEqual(pcm(d / "solo.wav"), pcm(d / "tracks/01.wav"))
            self.assertTrue(any(pcm(d / "tracks/02.wav")))
            report = json.loads(run("analyze", src, "--bars", "2", *opts))
            self.assertEqual(report["frames"], stop - start)
            self.assertEqual(json.loads(run("inspect", src))["voices"], ["a"])
