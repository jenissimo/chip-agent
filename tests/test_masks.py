import unittest

from pmusic.compiler import compile_text
from pmusic.host import Player


RATE = 22050
MUSIC = """tempo 137
rows 4
voice lead triangle 80
voice bass saw 60
pattern A
lead A4 C5?47 E5 -
bass A2 . E3 -
end
play A
sfx ping pulse 90 6 37
E6 . -
end
"""


def render(player, frames, events=(), block=127):
    return b"".join(player.chunks(frames, events, block))


class MaskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = compile_text(MUSIC)

    def test_silence_and_individual_music_voice(self):
        player = Player(self.data, RATE, 19)
        player.mask(0)
        self.assertEqual(render(player, 1000), b"\0" * 4000)
        player = Player(self.data, RATE, 19)
        player.mask(1)
        lead = render(player, 1000)
        self.assertNotEqual(lead, b"\0" * len(lead))
        player = Player(self.data, RATE, 19)
        player.mask(2)
        bass = render(player, 1000)
        self.assertNotEqual(bass, b"\0" * len(bass))
        self.assertNotEqual(lead, bass)

    def test_sfx_bus_can_be_isolated(self):
        player = Player(self.data, RATE, 11)
        player.mask(0x100)
        audio = render(player, 1200, [(17, "ping")])
        self.assertTrue(any(audio))
        player = Player(self.data, RATE, 11)
        player.mask(0)
        self.assertEqual(render(player, 1200, [(17, "ping")]), b"\0" * len(audio))

    def test_full_mask_matches_default(self):
        events = [(23, "ping"), (701, "ping")]
        normal = render(Player(self.data, RATE, 47), 1800, events)
        masked = Player(self.data, RATE, 47)
        masked.mask(0x1ff)
        self.assertEqual(render(masked, 1800, events), normal)

    def test_restoring_voice_has_same_state_as_always_audible(self):
        full = Player(self.data, RATE, 123)
        hidden = Player(self.data, RATE, 123)
        hidden.mask(2)
        render(full, 777, [(101, "ping")])
        render(hidden, 777, [(101, "ping")])
        hidden.mask(0x1ff)
        self.assertEqual(render(hidden, 1300, [(301, "ping")]),
                         render(full, 1300, [(301, "ping")]))

    def test_restoring_sfx_bus_keeps_effect_timing(self):
        full = Player(self.data, RATE, 3)
        hidden = Player(self.data, RATE, 3)
        full.mask(0x100)
        hidden.mask(0)
        render(full, 529, [(37, "ping")])
        render(hidden, 529, [(37, "ping")])
        hidden.mask(0x100)
        self.assertEqual(render(hidden, 900), render(full, 900))

    def test_stem_sum_is_within_rounding_budget(self):
        frames = 1600
        events = [(19, "ping"), (733, "ping")]
        full = memoryview(render(Player(self.data, RATE, 91), frames, events)).cast("h")
        stems = []
        for bit in (1, 2, 0x100):
            player = Player(self.data, RATE, 91)
            player.mask(bit)
            stems.append(memoryview(render(player, frames, events)).cast("h"))
        for index, value in enumerate(full):
            # The runtime divides the final sum once. At this level each stem
            # was divided separately, so a three-stem error of at most 2 is expected.
            self.assertLessEqual(abs(value - sum(stem[index] for stem in stems)), 2)

    def test_mask_rejects_invalid_values(self):
        player = Player(self.data)
        for value in (-1, 0x200, 1.5, None):
            with self.assertRaises(ValueError):
                player.mask(value)
