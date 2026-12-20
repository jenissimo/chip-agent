import subprocess
import tempfile
import unittest
import wave
from pathlib import Path

from pmusic.__main__ import bake, load
from pmusic.compiler import compile_text
from pmusic.host import BUILD, ROOT, Player
from pmusic.toolchain import compile_c


class StreamTests(unittest.TestCase):
    def test_start_muted(self):
        p = Player(load(ROOT / "examples/lanterns.pm"), music=False)
        self.assertFalse(any(b"".join(p.chunks(4096))))

    def test_native(self):
        exe = BUILD / "native-test.exe"
        compile_c([ROOT / "tests/native_test.c", ROOT / "native/pm.c"], exe)
        subprocess.run([exe], check=True)

    def test_bake_equals_live_across_loop(self):
        data = load(ROOT / "examples/lanterns.pm")
        rate = 22050
        frames = rate * 19
        events = [(1234, "step"), (189013, "coin")]
        def stream(seed, block):
            return Player(data, rate, seed).chunks(frames, events, block)
        live = b"".join(stream(41, 127))
        self.assertNotEqual(live, b"".join(stream(2, 512)))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "track.wav"
            bake(path, stream(41, 4096), rate)
            with wave.open(str(path)) as f:
                self.assertEqual((f.getnframes(), f.getframerate()), (frames, rate))
                self.assertEqual(f.readframes(frames), live)

    def test_effects(self):
        data = compile_text("sfx lo triangle 40 1 20\nA4\nend\nsfx hi pulse 50 2 25\nE5\nend")
        p = Player(data, music=False)
        p.trigger("lo")
        p.trigger("lo")
        with self.assertRaises(ValueError):
            p.trigger("lo")
        p.trigger("hi")
        pcm = b"".join(p.chunks(4410))
        self.assertTrue(any(pcm[:400]))
        self.assertFalse(any(pcm[-400:]))

    def test_truncated_input(self):
        data = load(ROOT / "examples/fx.pm")
        for end in range(len(data)):
            with self.assertRaises(ValueError):
                Player(data[:end])

    def test_a440(self):
        data = compile_text("voice a triangle 90\npattern A\na A4\nend")
        pcm = memoryview(b"".join(Player(data).chunks(44100))).cast("h")[::2]
        self.assertAlmostEqual(sum(a < 0 <= b for a, b in zip(pcm, pcm[1:])), 440, delta=1)
