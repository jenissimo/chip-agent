"""A single-frame reference exercises different paths from the fast mixer."""
from pathlib import Path
import unittest
from pmusic.compiler import compile_text
from pmusic.host import Player


class MixRuns(unittest.TestCase):
    def test_patch_clock_mask_and_simultaneous_effects(self):
        for file, names in (("glass", ("pearl","pearl")), ("lanterns", ("step","coin"))):
            data = compile_text((Path(__file__).parents[1]/"examples"/(file+".pm")).read_text(encoding="utf8"))
            for rate in (1000, 44100, 48000):
                def run(block):
                    player = Player(data,rate,41)
                    parts = []
                    for mask in (511, 256, 3, 511):
                        player.mask(mask)
                        parts.extend(player.chunks(rate//2,[(3,names[0]),(3,names[1])],block))
                    return b"".join(parts)
                with self.subTest(file=file,rate=rate):
                    self.assertTrue(run(1)==run(257))
