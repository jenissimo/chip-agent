from pathlib import Path
import os
import subprocess
import unittest

from pmusic.host import BUILD, ROOT
from pmusic.toolchain import compile_cpp


class YM2612Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.exe = BUILD / ("ym2612-test.exe" if os.name == "nt" else "ym2612-test")
        compile_cpp([
            ROOT / "tests/ym2612_test.cpp", ROOT / "native/chips/pm_chip.c",
            ROOT / "native/chips/ym2612/ym2612.cpp",
        ], cls.exe, includes=[ROOT])

    def test_register_vectors(self):
        subprocess.run([self.exe], cwd=ROOT, check=True)

    def test_full_load_budget(self):
        elapsed_ms = int(subprocess.check_output(
            [self.exe, "--bench"], cwd=ROOT, text=True).strip())
        self.assertLess(elapsed_ms, 4000)
