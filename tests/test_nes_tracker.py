from array import array
from itertools import islice
from pathlib import Path
import unittest
from pmusic.devices import parse, chunks

SOURCE = (Path(__file__).resolve().parents[1] / "examples/switchyard.pmc").read_text(encoding="utf8")


class NesTrackerTests(unittest.TestCase):
    def test_dpcm_memory(self):
        song = parse(SOURCE)
        self.assertEqual(song.metadata()["bank_bytes"], 193)
        self.assertEqual(song.memory[:16384], bytes(16384))
        self.assertEqual(song.period(0, 69), 253)
        self.assertEqual(song.period(2, 69), 126)
        events = [(444, "latch")]
        # Active music voices must not toggle the DMC bit mid-sample.
        plan = list(islice(song.plan(44100, 7, events), 6))
        trigger = dict(plan)[444]
        self.assertEqual(trigger[-3:], [(0x4012, 0), (0x4013, 12), (0x4015, 31)])
        self.assertFalse(any(addr == 0x4015 for at, row in plan if 444 < at < 7000 for addr, _ in row))
        def audio():
            return array("h", b"".join(chunks(song, 44100, 7, events, 256, 11025)))[::2]
        data = audio()
        self.assertFalse(any(data[:444]))
        self.assertGreater(max(data[4800:6000]), 500)
        self.assertLess(max(map(abs, data[8500:])), 3)
        song.memory = bytes(len(song.memory))
        self.assertFalse(any(audio()))

    def test_clock(self):
        song = parse(SOURCE)
        def take(n):
            return b"".join(chunks(song, 48000, 23, [(2603, "latch")], 511, 323005, n))
        pcm = take(1024)
        self.assertEqual(len(pcm), 323005*4)
        self.assertEqual(pcm, take(127))
        self.assertTrue(any(pcm))

    def test_reject_ambiguous_score(self):
        for text in [SOURCE.replace("pulse2", "pulse1"), SOURCE.replace("spark pulse1 1", "spark pulse1 4"),
                     SOURCE.replace("latch 9 ", "latch 16 "), SOURCE.replace("rail A2", "rail C0"),
                     SOURCE + "\ndpcm extra 5 0034", SOURCE.replace("sand noise 0", "typo noise 0")]:
            with self.assertRaises(ValueError):
                parse(text)
