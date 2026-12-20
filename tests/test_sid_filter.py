"""Run the C filter vectors with the configured C99 compiler."""
import subprocess
import unittest

from pmusic.host import BUILD, ROOT
from pmusic.toolchain import compile_c


class SidFilterTests(unittest.TestCase):
    def test_filter_vectors(self):
        output = BUILD / "sid-filter-test.exe"
        compile_c([ROOT / "tests/sid_filter_test.c",
                   ROOT / "native/chips/sid/sid_filter.c"], output,
                  includes=(ROOT, ROOT / "native/chips/sid"))
        subprocess.run([output], check=True)


if __name__ == "__main__":
    unittest.main()
