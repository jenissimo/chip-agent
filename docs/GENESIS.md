# Genesis tracker

`pmusic.genesis.Genesis` separates a compact PM01 tracker score from the
YM2612 and PSG register stream. It does not render samples. The common chip
host consumes `plan(rate, seed, events, mask)` and owns the clocked backends.

Start a source with `chip genesis ntsc` or `chip genesis pal`. Define normal
`voice`, `pattern`, `play` and `sfx` blocks exactly as in a `.pm` score. Give
every music voice a unique hardware lane.

```text
route bass fm1
route lead fm2
route square psg1
route hats noise
sfxroute shift fm6
```

Music lanes are `fm1` through `fm6`, `psg1` through `psg3`, and `noise`.
An effect explicitly steals its `sfxroute` until its final SFX row. Music
attacks on that lane are suppressed while the effect is active. The host
separates YM2612 key-off/key-on pairs that land on one output frame.

An FM declaration has algorithm, feedback, panning, AM sensitivity and PM
sensitivity. Four operator records are required. Their fields are multiplier,
total level, attack, decay, sustain rate, sustain level, release, detune,
rate scaling and AM enable.

```text
fm lead 5 2 lr 0 2
op lead 1 1 58 31 12 0 8 6 0 1 0
op lead 2 2 52 31 10 0 7 7 0 1 0
op lead 3 1 24 31 8 0 7 7 0 1 0
op lead 4 1 2 31 7 0 7 7 0 1 0
```

The first field after `op lead` is the operator number one through four.
Detune is signed `-3..3`. It is encoded to the YM detune field as magnitude
plus the negative bit. A note writes static operator configuration only when
the lane changes patch. Carrier TL is updated for each attack. The tracker
level becomes a 0.75 dB TL attenuation, so 50% is about 8 TL steps down and
does not collapse the carrier to silence.

`raw ROW ADDRESS VALUE` emits an absolute register write before tracker notes
on that one-based order row. Addresses `0x000..0x1ff` select YM2612 banks and
`0x200` sends one PSG byte. This is the escape hatch for LFO, CH3 special mode,
DAC and register experiments. It is intentionally a row command, not an audio
callback expression.

For the noise lane, the default is white noise with independent PSG clock
rates. Notes below C4 use `E6`, C4 through B4 use `E5`, and C5 or higher use
`E4`. This avoids `E7`, which clocks noise from PSG tone 3. Override it when
needed.

```text
noise hats periodic 3
```

Rate three deliberately uses the PSG3 source. The first argument may name a
voice or an effect that is routed to `noise`.

`mask` is the common tracker mask `0..511`. Bits zero through seven select
the eight source-order music voices. Bit eight selects all SFX. It is stable
when routes are reassigned. Muted voices do not schedule attacks. Raw writes
still run because they can affect audible lanes.

The source remains PM01 without the Genesis declarations. `Genesis.data` is
therefore available to inspection and freeze tools. `Genesis.source_map` keeps
the original pattern cell locations. `Genesis.metadata()` reports the region,
routes, raw rows, noise declarations and FM operator records.

See [overpass.pmc](../examples/overpass.pmc) for an original FM bass and lead,
FM chords, PSG melody and noise percussion, plus an FM6 lane-change effect.
The implementation validates lanes and register ranges. It does not allocate
or parse text in an audio callback. The current planner covers normal note
mode, LFO raw writes and register access. It does not translate tracker cells
to CH3 special frequencies, DAC sample streams, timers or CSM automatically.
