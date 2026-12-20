"""Encode one complete pass of each Zoo score with its player gain."""
import json
import subprocess
from zipfile import ZipFile, ZIP_DEFLATED

from build import GB, OUT, TEMP, TRACKS


def main():
    folder = OUT / "album-ii"
    folder.mkdir(exist_ok=True)
    with ZipFile(OUT / "Chip-Zoo-Album.zip", "w", ZIP_DEFLATED) as album:
        for i, (key, title, chip, *_) in enumerate(TRACKS, 1):
            song = json.loads((TEMP / (key+".json")).read_text(encoding="utf8"))
            mp3 = folder / f"{i:02} - {title}.mp3"
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", TEMP/(key+".wav"),
                            "-af", f"volume={song['gain']}", "-b:a", "192k", "-metadata",
                            "album=Chip Zoo II", "-metadata", f"track={i}", "-metadata",
                            f"title={title}", "-metadata", f"artist={chip}", mp3], check=True)
            album.write(mp3, mp3.name)
            album.writestr("scores/"+song["filename"], song["source"])
            if key in GB:
                album.write(TEMP/(key+".gbm"), "scores/"+key+".gbm")


if __name__ == "__main__":
    main()
