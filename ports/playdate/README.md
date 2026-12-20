# ChipAgent for Playdate

`pm_playdate.c` is a small adapter around the portable PM01/PM02 C runtime. The
game or Lua layer owns every loaded PM01/PM02 blob. It may reclaim a blob only after
the audio callback has consumed a later `pm_playdate_load` or `stop` command.
`pm_playdate_unregister()` first detaches the Playdate source, then releases
the Lua layer's retained copies.

The game thread may call `pm_playdate_load`, `pm_playdate_stop`,
`pm_playdate_mask`, and `pm_playdate_sfx`. They return zero when the bounded
eight-entry command queue is full. The callback drains at most the commands
present at the start of each 64-frame chunk. A producer cannot keep the
callback inside queue handling indefinitely. No allocation, file I/O, Lua call,
or resource decoding occurs in the callback.

`pm_playdate_render` receives Playdate's independent left and right buffers
and splits the portable runtime's interleaved PCM into them. PM01/PM02 currently
generates identical channels. This keeps the host correct if a later runtime
adds stereo output.

Build the native demo with its copied `lanterns.pmb` score:

```powershell
python ports/playdate/build.py
```

The resulting package is `build/playdate/ProcMusicM5.pdx`. The script takes
`--sdk`, `--gcc`, and `--out` for reproducible alternate locations. It uses the
configured Playdate SDK and an ARM GCC path. The main demo loads
`music/lanterns.pmb` from the PDX and plays `coin` when A is pressed.

The checked adapter path has host-mock PCM parity with `pm_render` and an ARM
device build. The [device report](../../docs/PLAYDATE_RESULTS.md) compares
15 cases on physical hardware, including GBM1 to GBM4 and an eight-voice
PM02 stress track with two FX. Use the suite for on-device measurements.
The [extended suite](../../docs/PLAYDATE_PROFILES.md) adds seven Eco cases.
Rebuild it with `python ports/playdate/build.py --suite --overturn ../overturn`.
The PM benchmarks use PMPlaydate. For GBM, link the `proc_music_gbm` target.
Keep the validated song and any shared bank alive until playback stops.

```c
#include "gbm_playdate.h"
static GbmPlaydate music;

// In setup, after validating the assets as in suite.c
gbm_playdate_init(&music, GBM_FULL);
chip_post_bank(&music.chip, CHIP_PLAY, 0, 0, song, bank);
SoundSource *source = pd->sound->addSource(gbm_playdate_render, &music, 1);
```

Use `GBM_ECO` at initialization to synthesize at 22,050 Hz. Both modes
require stereo buffers at 44,100 Hz. Full calls chip_render directly.
Eco uses cubic interpolation with a four-frame output delay and keeps
the channels separate. It trades treble and some timing precision for CPU.
The adapter reserves 1 KiB of sample storage. Eco computes two 256-frame
output blocks per refill, so a command may wait one extra callback (5.8 ms).
Full bypasses the buffer. A Full-only game can use chip_render directly.
Post SFX through the same chip queue. Detach the source before changing
quality or releasing the player and assets. Check queue and registration
results in game code.

Run `python ports/playdate/build.py --glass` for the PM02 demo in
`build/playdate/glass/GlassHarbour.pdx`. Use the same path as the final
argument to tests/kranker.ts and tests/verify_kranker.py.
