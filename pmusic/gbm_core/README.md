# ChipAgent GBM

The portable C99 core in this directory plays existing compact GBM music and
SFX banks from Game Boy Lab and Playdate Juice. It has no platform binding and
does not allocate memory on the render path. Its API is `core/chip.h`.

Build the offline renderer from the repository root:

```powershell
python pmusic/gbm_core/build.py
```

That creates `build/gbm-render.exe` on Windows and `build/gbm-render` on other
systems. It accepts a song or an SFX bank:

```powershell
build/gbm-render.exe pmusic/gbm_core/fixtures/iron_spire.gbm build/iron-spire.wav --loops 2
build/gbm-render.exe path/to/sfx.gbm build/hit.wav --sfx 3
build/gbm-render.exe path/to/song.gbm build/song.wav --bank path/to/band.gbank
```

Supported renderer controls are `--loops`, `--seconds`, `--rate`, `--mono`,
`--adpcm`, `--from`, `--sfx`, `--with`, `--bank`, and `--with-bank`. It writes
PCM WAV by default. Use a regular delivery encoder to make MP3 or another
lossy format after rendering, for example `ffmpeg -i song.wav song.mp3`.

`fixtures/iron_spire.gbm` is a small format-2 music fixture. It is copied from
Playdate Juice under the same MIT license. The complete source attribution and
license are in [NOTICE.md](NOTICE.md).

`encoder.py` is the matching MIT Python GBM 1–4 encoder. ChipAgent's
`pmusic.gbm` adapter creates only GBM 1 and 2, and calls this encoder without
changing its public functions.

Run `python pmusic/gbm_core/test.py` for a self-contained build-and-render smoke test.
