#!/usr/bin/env python3
"""Smoke-test the vendored GBM renderer against its checked-in format-2 song."""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
EXE = ROOT / "build" / ("gbm-render.exe" if sys.platform == "win32" else "gbm-render")


def main() -> int:
    built = subprocess.run([sys.executable, str(ROOT / "pmusic/gbm_core" / "build.py")], cwd=ROOT)
    if built.returncode:
        return built.returncode
    with tempfile.TemporaryDirectory(prefix="pmusic-gbm-") as temporary:
        wav = Path(temporary) / "fixture.wav"
        rendered = subprocess.run([
            str(EXE), str(ROOT / "pmusic/gbm_core" / "fixtures" / "iron_spire.gbm"), str(wav),
            "--seconds", "1", "--rate", "22050",
        ], cwd=ROOT)
        if rendered.returncode:
            return rendered.returncode
        data = wav.read_bytes()
        if len(data) <= 44 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
            print("error: renderer did not create a valid WAV header", file=sys.stderr)
            return 1
    print("GBM smoke test passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
