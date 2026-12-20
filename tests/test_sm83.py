"""Compare the portable GBM driver with captured music-box SM83 sessions."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from zipfile import ZipFile

from pmusic.host import BUILD, ROOT
from pmusic.toolchain import compile_c


class TraceTests(unittest.TestCase):
    def test_registers(self):
        legacy = ROOT / "pmusic/gbm_core"
        exe = BUILD / "trace-test.exe"
        sources = [legacy / "core" / (name + ".c") for name in ("gbm", "gbapu", "vox")]
        compile_c([legacy / "tools/trace_test.c", *sources], exe)
        with tempfile.TemporaryDirectory() as tmp, ZipFile(legacy / "fixtures/sm83.zip") as z:
            z.extractall(tmp)
            scenarios = sorted(p.stem for p in Path(tmp).glob("*.scn"))
            self.assertTrue(scenarios)
            subprocess.run([exe, tmp, *scenarios], check=True)
