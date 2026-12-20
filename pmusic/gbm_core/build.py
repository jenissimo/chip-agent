#!/usr/bin/env python3
"""Build the portable GBM WAV renderer with the platform C compiler."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CORE = ROOT / "pmusic/gbm_core" / "core"
sys.path.insert(0, str(ROOT))
from pmusic.host import BUILD
from pmusic.toolchain import compile_c

OUT = BUILD / ("gbm-render.exe" if os.name == "nt" else "gbm-render")
SOURCES = [
    ROOT / "pmusic/gbm_core" / "tools" / "gbm_render.c",
    CORE / "bank_codec.c",
    CORE / "chip.c",
    CORE / "gbapu.c",
    CORE / "gbm.c",
    CORE / "vox.c",
]


def main() -> int:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    compile_c(SOURCES, OUT)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (RuntimeError, subprocess.CalledProcessError) as error:
        print(f"error: {error}", file=sys.stderr)
        raise SystemExit(1)
