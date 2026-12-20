#!/usr/bin/env python3
"""Build the standalone M5 Playdate demo without copying source into its PDX."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent


def flags(sdk, source):
    return ["-mthumb", "-mcpu=cortex-m7", "-mfloat-abi=hard", "-mfpu=fpv5-sp-d16",
              "-D__FPU_USED=1", "-DTARGET_EXTENSION=1", "-DTARGET_PLAYDATE=1", "--specs=nosys.specs",
              "-mword-relocations", "-fno-common", "-O2", "-g", "-ffp-contract=off", "-fstack-usage",
              "-ffunction-sections", "-fdata-sections", "-nostartfiles", f"-I{sdk / 'C_API'}", f"-I{source}",
              f"-T{sdk / 'C_API/buildsupport/link_map.ld'}", "-Wl,--gc-sections", "-Wl,--emit-relocs"]


def suite_assets(package):
    import json
    sys.path.insert(0,str(ROOT))
    from pmusic.gbm_core.encoder import encode_song
    from pmusic.compiler import compile_text
    from pmusic.studio import hybrid
    for key in ("lanterns","glass","stress"):
        path = ROOT/"examples"/(("glass" if key=="stress" else key)+".pm")
        text = path.read_text(encoding="utf8")
        if key=="stress":
            text = text.replace("voice beat", "voice a @glass 42\nvoice b @tide 35\nvoice c @wood 30\nvoice beat")
            text = text.replace("  beat ", "  a C5 . G5 . E5 . D5 . C5 . G5 . E5 . D5 .\n  b E3 . . . . . . . A3 . . . . . . .\n  c G3 . . . C4 . . . E4 . . . D4 . . .\n  beat ")
        (package/(key+".bin")).write_bytes(compile_text(text))
    for key in ("dmg","dmg2","playdate","playdate2","pcm"):
        name = "playdate2" if key=="pcm" else key
        song = json.loads((ROOT/f"examples/zoo2/{name}.gbm.json").read_text(encoding="utf8"))
        if key=="pcm":
            song.update(version=3,bpm=180)
        (package/(key+".bin")).write_bytes(encode_song(song))
    out = package.parent/"hybrid"
    out.mkdir(exist_ok=True)
    hybrid(ROOT/"examples/fuse.json",out)
    shutil.copy2(out/"studio.gbank",package/"hybrid.bin")
    shutil.copy2(out/"fuse.gbm",package/"fuse.bin")


def studio(output, sdk, gcc, root, reference, suite=False, baseline=None):
    assets = root / "playdate/source"
    old = assets / "juice/chiptune"
    core = old if reference else ROOT / "pmusic/gbm_core/core"
    package = output / "Package"
    package.mkdir(parents=True, exist_ok=True)
    tag = "Original" if reference else "Proc"
    name = f"Studio{tag}"
    if suite: name = "ProcSuite"
    info = (HERE/"pdxinfo").read_text().replace("ChipAgent M5",name).replace("music.proc.m5","music.proc."+name.lower())
    (package/"pdxinfo").write_text(info)
    shutil.copy2(assets/"music/overturn.gbank", package/"samples.bin")
    for part in ("menu","play","multi"):
        shutil.copy2(old/f"music/studio_{part}.gbm", package/f"{part}.bin")
    elf = output/"pdex.elf"
    src = [HERE/"studio_bench.c"]
    opts = flags(sdk,core)
    if suite:
        suite_assets(package)
        pm = (baseline or ROOT)/"native"
        src = [HERE/"suite.c", HERE/"gbm_playdate.c", HERE/"pm_playdate.c", pm/"pm.c"]
        opts.append(f"-I{pm}")
        if not reference:
            opts.extend(["-O3","-flto","-DPM_ECO_BENCH"])
    subprocess.run([gcc,*opts,f'-DCORE_NAME="{tag}"',"-o",elf,
                    sdk/"C_API/buildsupport/setup.c", *src,
                    *(core/f"{unit}.c" for unit in ("chip","gbapu","gbm","vox")), "-lm"],check=True)
    shutil.copy2(elf, package/elf.name)
    subprocess.run([sdk/"bin/pdc.exe","-u",package,output/(name+".pdx")],check=True)


def main(output: Path, sdk: Path, gcc: Path, glass: bool, profile: bool = False) -> None:
    source = output / "Source"
    package = output / "Package"
    source.mkdir(parents=True, exist_ok=True)
    package.mkdir(parents=True, exist_ok=True)
    for file in ("demo_main.c", "pm_playdate.c", "pm_playdate.h", "pdxinfo"):
        shutil.copy2(HERE / file, source / file)
    for file in ("pm.c", "pm.h"):
        shutil.copy2(ROOT / "native" / file, source / file)
    song = "glass" if glass else "lanterns"
    score = source / "music" / f"{song}.pmb"
    score.parent.mkdir(exist_ok=True)
    subprocess.run([sys.executable, "-m", "pmusic", "build", ROOT / f"examples/{song}.pm", score], cwd=ROOT, check=True)
    common = flags(sdk, source)
    if glass:
        common.append("-DPM_GLASS")
    if profile:
        common.append("-DPM_PROFILE")
        shutil.copy2(HERE / "profile.h", source / "profile.h")
    elf = source / "pdex.elf"
    subprocess.run([gcc, *common, "-o", elf, sdk / "C_API/buildsupport/setup.c", source / "demo_main.c",
                    source / "pm_playdate.c", source / "pm.c"], check=True)
    # Keep only runtime artefacts. pdc copies unrecognised files as data.
    info = (HERE / "pdxinfo").read_text()
    if glass:
        info = info.replace("ChipAgent M5", "Glass Harbour").replace("music.proc.m5", "music.proc.glass")
    if profile:
        info = info.replace("ChipAgent M5", "ChipAgent Bench").replace("music.proc.m5", "music.proc.bench")
    (package / "pdxinfo").write_text(info)
    shutil.copy2(elf, package / "pdex.elf")
    (package / "music").mkdir(exist_ok=True)
    shutil.copy2(score, package / "music" / score.name)
    name = "MusicBench.pdx" if profile else "GlassHarbour.pdx" if glass else "ProcMusicM5.pdx"
    subprocess.run([sdk / "bin/pdc.exe", "-u", package, output / name], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path)
    demo = parser.add_mutually_exclusive_group()
    demo.add_argument("--glass", action="store_true", help="build the PM02 instrument demo")
    demo.add_argument("--profile", action="store_true", help="time three audio loads on device")
    demo.add_argument("--overturn", type=Path, help="Overturn root for the GBM4 benchmark")
    parser.add_argument("--suite",action="store_true",help="profile the full PM and GBM suite")
    parser.add_argument("--baseline",type=Path,help="reference PM source root for the suite")
    parser.add_argument("--reference", action="store_true", help="use Overturn's original chip sources")
    parser.add_argument("--sdk", type=Path, default=os.environ.get("PLAYDATE_SDK_PATH"))
    parser.add_argument("--gcc", type=Path, default=os.environ.get("ARM_GCC") or shutil.which("arm-none-eabi-gcc"))
    arguments = parser.parse_args()
    if not arguments.sdk:
        parser.error("set PLAYDATE_SDK_PATH or pass --sdk")
    if not arguments.gcc:
        parser.error("install arm-none-eabi-gcc on PATH or pass --gcc")
    if arguments.suite and not arguments.overturn:
        parser.error("--suite needs --overturn")
    if arguments.baseline and not (arguments.reference and arguments.suite):
        parser.error("--baseline needs --reference and --suite")
    if arguments.overturn:
        folder = "original" if arguments.reference else "studio"
        if arguments.suite:
            folder = "suite-"+folder
        studio((arguments.out or ROOT/"build/playdate"/folder).resolve(), arguments.sdk.resolve(),
               arguments.gcc.resolve(), arguments.overturn.resolve(), arguments.reference, arguments.suite,
               arguments.baseline.resolve() if arguments.baseline else None)
        sys.exit(0)
    if arguments.reference:
        parser.error("--reference needs --overturn")
    folder = "profile" if arguments.profile else "glass" if arguments.glass else ""
    out = arguments.out or ROOT / "build/playdate" / folder
    main(out.resolve(), arguments.sdk.resolve(), arguments.gcc.resolve(), arguments.glass, arguments.profile)
