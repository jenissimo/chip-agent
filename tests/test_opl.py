"""Run OPL2 and OPL3 register vectors through the public C ABI."""
from pathlib import Path
import os
import subprocess
import unittest

from pmusic.host import BUILD, ROOT
from pmusic.toolchain import compile_cpp


class OplTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.exe = BUILD / ("opl-test.exe" if os.name == "nt" else "opl-test")
        compile_cpp([
            ROOT / "tests/opl_test.cpp", ROOT / "native/chips/pm_chip.c",
            ROOT / "native/chips/opl/opl.cpp",
        ], cls.exe, includes=[ROOT])

    def test_register_vectors(self):
        subprocess.run([self.exe], cwd=ROOT, check=True)

    def test_full_load_budget(self):
        elapsed_ms = int(subprocess.check_output([self.exe, "--bench"], cwd=ROOT, text=True).strip())
        self.assertLess(elapsed_ms, 4000)


if __name__ == "__main__":
    unittest.main()
