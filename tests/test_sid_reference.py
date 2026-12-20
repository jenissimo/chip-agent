"""Independent black-box vectors for the SID backend.

The C program only uses the public SID and chip-bus headers.  Its expected
phase derives from the published SID frequency relation, rather than from
private fields of the implementation under test.
"""
from pathlib import Path
import os
import subprocess
import unittest

from pmusic.host import BUILD, ROOT
from pmusic.toolchain import compile_c


class SidReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        BUILD.mkdir(exist_ok=True)
        cls.executable = BUILD / ("sid-reference.exe" if os.name == "nt" else "sid-reference")
        compile_c([
            ROOT / "tests/sid_reference.c",
            ROOT / "native/chips/pm_chip.c",
            ROOT / "native/chips/sid/sid.c",
            ROOT / "native/chips/sid/sid_filter.c",
        ], cls.executable, includes=[ROOT])

    def test_reference_vectors(self):
        subprocess.run([self.executable], check=True, cwd=ROOT)

    def test_full_load_budget(self):
        """A compact regression guard, measured separately from process start."""
        elapsed_ms = int(subprocess.check_output(
            [self.executable, "--bench"], cwd=ROOT, text=True).strip())
        # The program measures 10,000 actual 128-frame full-load renders using
        # clock(), excluding compiler and process startup.  This deliberately
        # generous regression limit catches accidental unbounded work.
        self.assertLess(elapsed_ms, 4000)


if __name__ == "__main__":
    unittest.main()
