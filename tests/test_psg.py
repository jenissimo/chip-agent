"""Register vectors and bounded-load check for the Sega VDP PSG backend."""
from pathlib import Path
import os
import subprocess
import time
import unittest

from pmusic.host import BUILD, ROOT
from pmusic.toolchain import compile_c


class PSGTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.exe = BUILD / ("psg-test.exe" if os.name == "nt" else "psg-test")
        compile_c([ROOT / "tests/psg_test.c", ROOT / "native/chips/psg/psg.c"],
                  cls.exe, includes=(ROOT,))

    def test_register_vectors(self):
        subprocess.run([self.exe], check=True, cwd=ROOT)

    def test_full_load_budget(self):
        samples = []
        for _ in range(5):
            start = time.perf_counter()
            subprocess.run([self.exe, "--load"], check=True, cwd=ROOT, stdout=subprocess.DEVNULL)
            samples.append(time.perf_counter() - start)
        # 256000 frames are 2000 blocks of 128 at an approximate 48 kHz rate.
        self.assertLess(sorted(samples)[2] / 2000, 0.002)


if __name__ == "__main__":
    unittest.main()
