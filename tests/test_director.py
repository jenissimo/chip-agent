from pathlib import Path
import os
import subprocess
import tempfile
import unittest

from pmusic.compiler import compile_text
from pmusic.host import ROOT
from pmusic.toolchain import compile_c


SCORE_A = """tempo 120
rows 16
voice lead saw 90
pattern a
lead A3 . C4 . E4 . C4 . A3 . - . A3 . C4 .
end
play a
"""
SCORE_B = """tempo 120
rows 16
instrument bell 8
step 1 triangle 0 100
step 4 triangle 0 72
release 2
step 2 triangle 0 0
end
voice lead @bell 90
pattern b
lead A2 . E3 . A3 . E3 . A2 . - . A2 . E3 .
end
play b
"""


class DirectorTests(unittest.TestCase):
    def test_director(self):
        with tempfile.TemporaryDirectory() as path:
            temp = Path(path)
            first, second = temp / "a.pmb", temp / "b.pmb"
            first.write_bytes(compile_text(SCORE_A))
            second.write_bytes(compile_text(SCORE_B))
            exe = temp / ("director.exe" if os.name == "nt" else "director")
            compile_c([ROOT / "tests/director_test.c", ROOT / "native/pm.c",
                       ROOT / "native/pm_state.c", ROOT / "native/director/director.c"], exe,
                      includes=[ROOT])
            subprocess.run([exe, first, second], check=True, cwd=ROOT)


if __name__ == "__main__":
    unittest.main()
