#!/usr/bin/env python3
"""Build Studio.html, a self-contained offline audition pad."""
from __future__ import annotations

import argparse
import subprocess
import sys
import base64
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
KITS = (
    ("iron", "Iron Arcade", "Lockjaw", "Industrial metal · 158 BPM"),
    ("prism", "Prism Breaks", "Afterimage", "Jungle · 172 BPM"),
    ("velvet", "Velvet Circuit", "Pocket Change", "Jazz funk · 112 BPM"),
)
SOURCES = (
    ("Пресеты", BUILD / "studio-12"),
    ("Rock bank", BUILD / "studio-rock"),
    *((title, BUILD / f"studio-{key}") for key, title, _, _ in KITS),
)
LOOPS = (
    *((song, BUILD / f"demo-{key}" / f"{key}.wav", f"{title} · {genre}") for key, title, song, genre in KITS),
    ("Fuse", BUILD / "fuse" / "fuse.wav", "Гибридный рендер"),
    ("Overturn menu", BUILD / "rock-repro" / "menu.wav", "GBM4 · меню"),
    ("Overturn play", BUILD / "rock-repro" / "play.wav", "GBM4 · игра"),
    ("Overturn multi", BUILD / "rock-repro" / "multi.wav", "GBM4 · мультиплеер"),
)


def audio(path: Path) -> str:
    return "data:audio/wav;base64," + base64.b64encode(path.read_bytes()).decode()


def build_assets() -> None:
    def studio(*args):
        subprocess.run([sys.executable, "-m", "pmusic", "studio", *args], cwd=ROOT, check=True)

    studio("bank", BUILD / "studio-12")
    studio("bank", BUILD / "studio-rock", "--bank", "rock")
    for key, *_ in KITS:
        studio("bank", BUILD / f"studio-{key}", "--bank", key)
        studio("build", f"examples/{key}.json", BUILD / f"demo-{key}", "--preview")
    studio("build", "examples/fuse.json", BUILD / "fuse", "--preview")
    studio("build", "studio/songs/overturn_rock.cjs", BUILD / "rock-repro", "--preview")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true", help="regenerate banks and demo loops first")
    if parser.parse_args().build:
        build_assets()
    banks = []
    for title, directory in SOURCES:
        manifest = json.loads((directory / "bank.json").read_text(encoding="utf8"))
        for entry in manifest:
            entry["data"] = audio(directory / entry["file"])
        banks.append({"id": directory.name.removeprefix("studio-"), "title": title, "items": manifest})
    loops = [dict(name=name, detail=detail, data=audio(path)) for name, path, detail in LOOPS]
    payload = json.dumps({"banks": banks, "loops": loops}, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    template = (ROOT / "studio" / "preview.html").read_text(encoding="utf8")
    template += "\n<!--\n" + (ROOT/"LICENSE").read_text(encoding="utf8") + "\n-->\n"
    destination = BUILD / "Studio.html"
    destination.write_text(template.replace("@@PAYLOAD@@", payload), encoding="utf8")
    print(f"{destination} · {destination.stat().st_size / 1048576:.1f} MiB · {sum(len(x['items']) for x in banks)} samples")


if __name__ == "__main__":
    main()
