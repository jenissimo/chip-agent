# GBM playback core

`tools/trace_test.c` and `fixtures/sm83.zip` come from Playdate Juice
`test/chiptune/trace_test.c` and `golden.zip` under the same MIT license.
The harness includes this tree's gbm.h. Traces originate from music-box
running in binjgb. Wave RAM writes are excluded and timer block placement
follows the recorded state.

`pmusic/gbm_core/core` and `pmusic/gbm_core/tools/gbm_render.c` are based on the C99 GBM engine from
`../playdate-juice/chiptune` and its offline renderer. The matching
Python encoder in `pmusic/gbm_core/encoder.py` is copied from
`../playdate-juice/tools/gbm_format.py`. They are
copyright 2026 jenissimo and distributed under the [MIT License](LICENSE).

ChipAgent adds optional keyword arguments to disable row RLE and stream
sharing in the encoder for bench_gbm.py. Both remain enabled by default.

The core supports GBM formats 1 through 4.

- Format 1 uses the register-accurate DMG APU backend.
- Formats 2 through 4 use Vox, including tracker voices, embedded PCM and
  shared `.gbank` sample banks.
- Music and SFX share the driver. Two priority SFX slots can borrow tracker
  voices and duck the remaining music.

This folder is kept as the compatibility boundary for existing GBM content.
New ChipAgent features may target a separate format while still rendering and
shipping GBM assets through this core.

ChipAgent changes the APU integration and Vox mixing loops. The GBM4
sample cursor uses the Overturn float progression for PCM parity. See
[Studio provenance](../../studio/PROVENANCE.md) for the bank generator.
