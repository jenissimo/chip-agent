import os
import subprocess
import unittest
from pmusic.host import BUILD, ROOT
from pmusic.toolchain import compile_c

class NesTests(unittest.TestCase):
    def test_vectors(self):
        out = BUILD / ("nes-test.exe" if os.name == "nt" else "nes-test")
        compile_c([ROOT / "tests/nes_test.c", ROOT / "native/chips/pm_chip.c",
                   ROOT / "native/chips/nes/nes.c"], out, includes=[ROOT])
        subprocess.run([out], check=True, cwd=ROOT)

if __name__ == "__main__": unittest.main()
