<img src="site/mark.svg" width="76" alt="ChipAgent">

# ChipAgent

Write game music and sound effects in plain text. Give an AI agent a motif, a chip and a gameplay cue, then review the score, listen to a seeded render and ship the same material as a live soundtrack or a baked file.

**[Listen to three clips](https://jenissimo.github.io/chip-agent/)** · [Chip Zoo](https://jenissimo.github.io/chip-agent/zoo/) · [Studio](https://jenissimo.github.io/chip-agent/studio/) · [Offline downloads](https://github.com/jenissimo/chip-agent/releases/latest) · [По-русски](README.ru.md)

Zoo has 18 pieces across nine profiles with a voice mixer and an interactive scene. Studio lets you audition five sample banks, including the guitars and drums from Overturn. Both full players bundle their audio and can take a moment to open.

## First render

Use Python 3.11+ and a C compiler. The first render builds the native player locally. FM also uses C++17. Clang works on Windows with the Windows SDK and Visual Studio C++ tools. Set `CC` and `CXX` to override compiler discovery.

```sh
git clone https://github.com/jenissimo/chip-agent.git
cd chip-agent
python -m pip install .
chipagent check examples/lanterns.pm
chipagent render examples/lanterns.pm build/lanterns.wav --seconds 8 --seed 41 --sfx coin@6
```

You can also run `python -m pmusic` from the checkout. The [release wheel](https://github.com/jenissimo/chip-agent/releases/latest) includes the native sources. Download the repository for examples and platform projects. WAV needs no encoder. Install FFmpeg for MP3 and ffplay for live playback. Studio uses Node.js and FFmpeg. Only run trusted Studio JavaScript.

## Pick a starting point

| Goal | Source | Guide |
| --- | --- | --- |
| Write tracker rows and priority SFX | [Lanterns](examples/lanterns.pm) | [Cookbook](docs/COOKBOOK.md) |
| Generate variations from motifs | [Compass](examples/compass.pma) | [Composition](docs/COMPOSITION.md) |
| Score exploration, alarm, combat and victory | [Fortress](examples/fortress/game.json) | [Scenes](docs/SCENE.md) |
| Program chip voices and slides | [Zoo scores](examples/zoo2) | [Tracker effects](docs/TRACKER_FX.md) |
| Layer generated samples over tracker parts | [Iron Arcade](examples/iron.json) | [Studio](docs/STUDIO.md) |
| Embed playback in a game | [Native code](native) | [Ports](docs/PORTS.md) · [Playdate](docs/PLAYDATE_PROFILES.md) |

For coding agents, install the [ChipAgent skill](skills/chip-agent/SKILL.md) or point your agent at [AGENTS.md](AGENTS.md). Try “Write a looping chase theme for Genesis, give the bass a reply in bar four and render a separate pickup SFX.”

## Sound engines

Game Boy APU, Playdate GBM, NES, Genesis YM2612 + PSG, SN76489, SID 6581 and 8580, OPL2 and OPL3. The FM cores are independent implementations. [FM comparisons](docs/FM_PARITY.md) describe the tested software reference and coverage. These tests do not establish cycle accuracy on hardware.

## Development

```sh
python -m unittest discover -s tests
python pmusic/gbm_core/test.py
```

To rebuild the listening site, run `python zoo/build.py`, `python studio/preview.py --build` and `python tools/pages.py` in that order. Zoo also needs Clang with the WebAssembly target and wasm-ld. Open `build/pages/index.html`.

[MIT](LICENSE) covers the project code and original music. See [GBM origins](pmusic/gbm_core/NOTICE.md) and [Studio origins](studio/PROVENANCE.md).
