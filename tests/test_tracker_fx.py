from itertools import takewhile
from math import ceil
import unittest

from pmusic.devices import parse
from pmusic.timeline import timeline
from pmusic.tracker_fx import Bend


def score(*commands, chip="sid 8580 pal", notes="A4 . - ."):
    source = (f"chip {chip}\ntempo 137\nrows 4\nvoice lead saw 80\n"
              f"pattern p\nlead {notes}\nend\nplay p\n")
    return source + "".join(f"fx p lead 1 {cmd}\n" for cmd in commands)


class TrackerFxTests(unittest.TestCase):
    def test_validation(self):
        for cmd in ("delay 6", "drop 12 0", "glide C5?50 2", "retrig 1 33",
                    "cut 0", "vib 20 1", "arp 7", "vol 101", "wave sine", "bogus 1"):
            with self.subTest(cmd=cmd), self.assertRaisesRegex(ValueError, "line 9"):
                parse(score(cmd))
        for target in ("other lead 1", "p typo 1", "p lead 0", "p lead 2", "p lead 3", "p lead 5"):
            with self.subTest(target=target), self.assertRaisesRegex(ValueError, "line 9"):
                parse(score() + f"fx {target} cut 2")
        for cmd in ("glide B4 4", "drop 7 1"):
            with self.subTest(cmd=cmd), self.assertRaisesRegex(ValueError, "line 10"):
                parse(score("drop 12 3", cmd))
        for chip in ("nes ntsc\napu lead noise", "nes ntsc\ndpcm lead 5 00",
                     "genesis ntsc\nroute lead noise"):
            with self.subTest(chip=chip), self.assertRaisesRegex(ValueError, "cannot bend"):
                parse(score("glide D5 3", chip=chip))
        with self.assertRaisesRegex(ValueError, "SID"):
            parse(score("wave triangle", chip="opl2\nroute lead ch1"))

    def test_glide_only_writes_pitch_registers(self):
        # A4 to C5 stays within a single 2A03 timer high byte.
        for chip, registers in (
            ("sid 6581 pal", [0, 1]),
            ("sid 8580 ntsc", [0, 1]),
            ("nes ntsc\napu lead pulse1", [0x4002]),
            ("nes ntsc\napu lead triangle", [0x400a]),
            ("genesis ntsc\nroute lead fm1", [0xa4, 0xa0]),
            ("genesis ntsc\nroute lead psg1", [0x200, 0x200]),
            ("opl2\nroute lead ch1", [0xa0, 0xb0]),
            ("opl3\nroute lead ch10", [0x1a0, 0x1b0]),
        ):
            with self.subTest(chip=chip):
                song = parse(score("glide C5 2", chip=chip))
                plan = takewhile(lambda e: e[0] < 4800, song.plan(44100, 1, []))
                updates = [(at, writes) for at, writes in plan if at]
                self.assertEqual([at for at, _ in updates],
                                 [ceil(i * 15 * 44100 / (24 * 137)) for i in range(1, 9)])
                self.assertNotEqual(updates[0][1], updates[-1][1])
                for _, writes in updates:
                    self.assertEqual([addr for addr, _ in writes], registers)
                    if chip.startswith("opl"):
                        self.assertTrue(writes[-1][1] & 0x20)  # key stays on
                    if registers[0] == 0x200:
                        self.assertEqual(writes[0][1] & 0xf0, 0x80)  # period latch

    def test_extreme_bends_and_retriggers_clamp_to_hardware_limits(self):
        for chip, command, limit, attack in (
            ("sid 8580 pal", "glide G9 2", {0: 255, 1: 255}, (4, 33)),
            ("nes ntsc\napu lead pulse1", "drop 70 2", {0x4002: 255, 0x4003: 15}, (0x4001, 9)),
            ("genesis ntsc\nroute lead fm1", "glide G9 2", {0xa4: 63, 0xa0: 255}, (0x28, 0xf0)),
            ("opl2\nroute lead ch1", "glide G9 2", {0xa0: 255, 0xb0: 63}, (0xb0, 31)),
        ):
            with self.subTest(chip=chip):
                song = parse(score(command, "retrig 2 1", chip=chip))
                plan = takewhile(lambda e: e[0] < 4800, song.plan(44100, 1, []))
                registers = {}
                snapshots = []
                for _, writes in plan:
                    self.assertTrue(all(0 <= value <= 255 for _, value in writes))
                    registers.update(writes)
                    snapshots.append({a: registers.get(a) for a in limit})
                # The last held update and the new attack both reach saturation.
                self.assertEqual(snapshots[-2:], [limit, limit])
                self.assertIn(attack, writes)

    def test_delay_retrigger_and_cut_across_rows(self):
        song = parse(score("delay 3", "vol 45", "wave triangle", "retrig 2 5", "cut 6"))
        for rate in (22050, 44100, 48000):
            # Cut wins over the third repeat at tick 9. No row-by-row rounding.
            stream = takewhile(lambda e: e[1] != 400, timeline(song, rate, 1, []))
            events = [(at, notes[0]) for at, _, notes in stream if notes]
            expected = []
            for start in range(0, 400 * 6, 24):
                for tick, note in ((3, 69), (5, 69), (7, 69), (9, 255), (12, 255)):
                    frame = ceil((start + tick) * 15 * rate / (137 * 6))
                    expected.append((frame, note))
            self.assertEqual([(at, n) for at, (_, n, _, _) in events], expected)
            for _, (_, n, wave, vol) in events:
                if n != 255:
                    self.assertIsInstance(n, int)
                    self.assertEqual((wave, vol), (1, 45))

    def test_drop_eases_to_target_and_stops(self):
        song = parse(score("drop 16 2"))
        events = takewhile(lambda e: e[1] != 2, timeline(song, 48000, 1, []))
        pitches = [n for _, _, notes in events for _, n, _, _ in notes]
        self.assertEqual(len(pitches), 9)
        self.assertEqual(pitches[::4], [69, 55, 53])
        self.assertTrue(all(isinstance(n, Bend) for n in pitches[1:]))

    def test_new_cell_cancels_pending_effects_even_on_a_tick_boundary(self):
        for replacement, note in (("C5", 72), ("-", 255)):
            song = parse(score("vib 25 4", "arp 4 7", "retrig 6 2", "cut 10",
                               notes=f"A4 {replacement} . ."))
            events = takewhile(lambda e: e[1] != 4, timeline(song, 44100, 1, []))
            pitches = [n for _, _, notes in events for _, n, _, _ in notes]
            self.assertEqual(len(pitches), 25)
            self.assertEqual(pitches[::4], [69, 73.25, 76, 68.75, 73, 76.25, note])
