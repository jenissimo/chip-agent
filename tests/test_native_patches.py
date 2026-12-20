"""Compile the PM02 C-path independently of the shared host DLL."""
import subprocess
import unittest

from pmusic.host import BUILD, ROOT
from pmusic.toolchain import compile_c


class NativePatchTests(unittest.TestCase):
    def test_pm02_and_no_patch_build(self):
        patch = BUILD / "native-patch-test.exe"
        compile_c([ROOT / "tests/native_patch_test.c", ROOT / "native/pm.c"], patch)
        subprocess.run([patch], check=True)
        compact = BUILD / "native-patch-no-patches.exe"
        # The compact build excludes patch fields and PM02 parsing entirely.
        compile_c([ROOT / "tests/native_test.c", ROOT / "native/pm.c"], compact,
                  defines=("PM_NO_PATCHES",), includes=(ROOT / "native",))
        subprocess.run([compact], check=True)


if __name__ == "__main__":
    unittest.main()
