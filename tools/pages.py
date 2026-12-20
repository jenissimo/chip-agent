"""Package the offline players and three short web previews for GitHub Pages."""
import array
import json
from pathlib import Path
import shutil
import subprocess
import wave

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
OUT = BUILD / "pages"
SONGS = [
    ("genesis", "Chrome Rush", "YM2612 + PSG", "#c4ff67", "zoo2/genesis.pmc", "zoo2-pcm/genesis.wav"),
    ("opl3", "Rain Line", "OPL3", "#b8abff", "zoo2/opl3.pmc", "zoo2-pcm/opl3.wav"),
    ("iron", "Lockjaw", "GBM4 · IRON ARCADE", "#ffab79", "iron.json", "demo-iron/iron.wav"),
]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT/".nojekyll").touch()
    shutil.copyfile(ROOT/"site/mark.svg", OUT/"mark.svg")
    for page, source in [("studio", "Studio.html"), ("zoo", "zoo/index.html")]:
        (OUT/page).mkdir(exist_ok=True)
        shutil.copyfile(BUILD/source, OUT/page/"index.html")
    clips = []
    for key, title, chip, color, score, file in SONGS:
        src = BUILD / file
        with wave.open(str(src)) as wav:
            samples = array.array("h", wav.readframes(wav.getframerate()*12))
        peaks = [max(map(abs, samples[i*len(samples)//70:(i+1)*len(samples)//70])) for i in range(70)]
        clips.append([key,title,chip,color,score,[max(2, round(60*v/max(peaks))) for v in peaks]])
        subprocess.run(["ffmpeg","-loglevel","error","-y","-i",src,"-t","12","-af",
                        "loudnorm=I=-15:TP=-1.5:LRA=8,afade=t=out:st=11.6:d=0.4",
                        "-ar","44100","-b:a","192k","-map_metadata","-1",OUT/(key+".mp3")],check=True)
    template = (ROOT/"site/index.html").read_text(encoding="utf8")
    (OUT/"index.html").write_text(template.replace("@@CLIPS@@",json.dumps(clips)),encoding="utf8")


if __name__ == "__main__":
    main()
