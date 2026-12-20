"""Compare entire Overturn GBM4 loops using the same host and two independent cores."""
from pathlib import Path
import argparse
import sys
import wave
import subprocess


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pmusic.toolchain import compile_c


def renderers(old, out):
    for name, core in (("original",old),("proc",ROOT/"pmusic/gbm_core/core")):
        # Rebind the relative includes in the shared host to the selected core.
        folder = out/name
        folder.mkdir(exist_ok=True, parents=True)
        host = folder/"render.c"
        host.write_text((ROOT/"pmusic/gbm_core/tools/gbm_render.c").read_text(encoding="utf8").replace("../core/",""),encoding="utf8")
        exe = folder/"render.exe"
        compile_c([host,*(core/(c+".c") for c in ("gbapu","chip","vox","gbm","bank_codec"))],exe,includes=[core])
        yield exe


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("overturn",type=Path)
    parser.add_argument("--reuse",action="store_true",help="use previously rebuilt studio assets")
    args = parser.parse_args()
    root = args.overturn.resolve()/"playdate/source"
    old = root/"juice/chiptune"
    out = ROOT/"build/overturn"
    players = list(renderers(old,out))
    rebuilt = out/"rebuilt"
    if not args.reuse:
        subprocess.run([sys.executable,"-m","pmusic","studio","build",
                    "studio/songs/overturn_rock.cjs",rebuilt],cwd=ROOT,check=True)
    assert (rebuilt/"studio.gbank").read_bytes() == (root/"music/overturn.gbank").read_bytes()
    from ports.playdate.build import suite_assets
    suite_assets(out)
    for key in ("menu","play","multi","dmg","dmg2","playdate","playdate2","pcm","fuse"):
        song = out/(key+".bin")
        opts = []
        if key in ("menu","play","multi"):
            song = rebuilt/(key+".gbm")
            assert song.read_bytes() == (old/f"music/studio_{key}.gbm").read_bytes()
            opts = ["--bank",rebuilt/"studio.gbank"]
        elif key == "fuse":
            opts = ["--bank",out/"hybrid.bin"]
        data = []
        for exe in players:
            wav = exe.parent/(key+".wav")
            subprocess.run([exe,song,wav,*opts,"--rate","44100","--loops","1"],check=True)
            with wave.open(str(wav)) as w:
                assert w.getnchannels()==2 and w.getframerate()==44100
                data.append(w.readframes(w.getnframes()))
        assert data[0] == data[1] and any(data[0]), key
        print(key, len(data[0])//4, "frames, identical PCM")


if __name__ == "__main__":
    main()
