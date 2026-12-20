"""Run the public C layered-effects contract."""
import os
from pathlib import Path
import subprocess
import unittest

from pmusic.host import BUILD, ROOT
from pmusic.toolchain import compile_c


class LayersTests(unittest.TestCase):
    def test_contract(self):
        output = BUILD / ("layers-test-worker.exe" if os.name == "nt" else "layers-test-worker")
        compile_c([
            ROOT / "tests/layers_test.c", ROOT / "native/layers/layers.c",
            ROOT / "native/pm.c", ROOT / "native/pm_state.c",
        ], output, includes=(ROOT,))
        subprocess.run([output], cwd=ROOT, check=True)


if __name__ == "__main__":
    unittest.main()
