import unittest

from pmusic.__main__ import load
from pmusic.compiler import compile_text
from pmusic.freeze import freeze
from pmusic.host import Player, ROOT


class FreezeTests(unittest.TestCase):
    def test_native_choices_match_first_traversal(self):
        data = load(ROOT / "examples/lanterns.pm")
        for seed in (0, 1, 41, 4294967295):
            fixed = freeze(data, seed)
            def render(score, rng):
                return b"".join(Player(score, 22050, rng).chunks(392000, [(3456, "coin")]))
            self.assertEqual(render(data, seed), render(fixed, 23))
            self.assertEqual(freeze(fixed, 123), fixed)

    def test_zero_chance_and_reuse(self):
        data = compile_text("voice l saw 99\npattern A\nl D5?0\nend\nplay A A A")
        fixed = freeze(data, 0)
        self.assertEqual(fixed[7], 1)
        self.assertFalse(any(b"".join(Player(fixed).chunks(32000))))
