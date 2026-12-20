#!/usr/bin/env python3
"""Build the fixed-memory PM01 WebAssembly module with LLVM only."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pmusic.compiler import compile_text

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "web" / "pm.wasm"


def executable(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    candidate = Path("C:/Program Files/LLVM/bin") / f"{name}.exe"
    if candidate.is_file():
        return str(candidate)
    raise FileNotFoundError(f"LLVM {name} was not found")


def build() -> Path:
    clang = os.environ.get("CLANG") or executable("clang")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    command = [
        clang, "--target=wasm32", "-std=c99", "-O2", "-Wall", "-Wextra",
        "-nostdlib", "-Wl,--no-entry", "-Wl,--export-memory", "-Wl,--strip-all",
        "-Wl,--initial-memory=131072", "-Wl,--max-memory=131072",
        "-Wl,-z,stack-size=8192", "-I", str(ROOT / "web" / "include"),
        "-I", str(ROOT / "native"),
        str(ROOT / "web" / "runtime.c"), str(ROOT / "native" / "pm.c"),
        "-o", str(OUT),
    ]
    subprocess.run(command, check=True)
    for filename in ("index.html", "pm-worklet.js", "demo.js"):
        shutil.copyfile(ROOT / "web" / filename, OUT.parent / filename)
    # Keep the demo self-contained in the same directory a static server exposes.
    for demo in ("lanterns", "glass"):
        source = (ROOT / "examples" / f"{demo}.pm").read_text(encoding="utf-8")
        (OUT.parent / f"{demo}.pmb").write_bytes(compile_text(source))
    return OUT


if __name__ == "__main__":
    try:
        output = build()
        print(f"{output} {output.stat().st_size} bytes")
    except (FileNotFoundError, subprocess.CalledProcessError) as error:
        sys.exit(f"web build: {error}")
