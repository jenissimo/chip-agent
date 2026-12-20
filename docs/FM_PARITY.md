# FM register compatibility

ChipAgent implements the three Yamaha models used by the game runtime in
C++17. The existing PMChipBackend interface and clock domains are preserved.
The code under native/chips builds without a third-party FM library. Both
cores use the same compile-time quarter-sine and exponential calculations
and an integer envelope clock in [fm_math.h](../native/chips/fm_math.h).

The comparison target is the previous ChipAgent adapter using
[ymfm revision 7c148285](https://github.com/aaronsgiles/ymfm/tree/7c14828549bcfc0fde5347aa32518eb25386d68b).
Its register behavior and output were consulted during development. The
original integration removed the YM2612 DC offset and folded OPL3 A+C and
B+D to stereo. Those decisions remain part of the output contract.

| Model | Implemented in ChipAgent |
|---|---|
| [YM2612](YM2612.md) | Six voices, four operators, eight algorithms, feedback, pitch latch, detune, per-operator gates, SSG-EG, AM/PM, channel 3 special frequencies, stereo routing, DAC on voice 6 |
| [YM3812](OPL.md) | Nine voices, additive and serial algorithms, feedback, delayed modulation, four waves, KSL, KSR, tremolo, vibrato, rhythm keys, noise generator, mono output quantization |
| [YMF262](OPL.md) | Two banks, eighteen channels, eight waves, six switchable four-operator pairs, four pair algorithms, A/B/C/D routing folded to stereo |

## Reproduce the comparison

From the repository root, with Python 3.11+, a C++17 compiler and the normal
Zoo build tools, run

```sh
python -m unittest discover -s tests -p test_fm_parity.py
python zoo/build.py genesis genesis2 opl2 opl22 opl3 opl32
python tests/fm_parity.py --masters
```

The first command renders 159 register traces through the public backend
and compares SHA-256 digests of interleaved little-endian PCM16 against
[the captured reference](../tests/fm_vectors.sha256). The traces include
30 seeded phrases with register changes and retriggers. The last command
checks six complete stereo tracks totalling 7,621,499 frames, before the
browser applies playback gain. All 159 traces and six masters matched
byte for byte on Windows x64. An optional direct comparison takes a local
checkout of the previous ChipAgent source tree as the positional argument
to tests/fm_parity.py. No reference checkout is needed for regression tests.

## Boundaries

- This covers the audio path of three chips. It does not implement the
  full ymfm C++ API, its other chip families or its serialized state format.
- The host accepts register writes and address/data ports. Use
  pm_ym2612_copy or pm_opl_copy for in-process checkpoints between two
  constructed instances of the same model. They preserve partial sample
  holds, operators, gates, feedback, LFO, mute state and timers.
- Timer flags, port access and checkpoint continuity have separate tests.
  The former host did not service timer callbacks. Internal timers resolve
  at native sample boundaries. Poll status instead of expecting external
  interrupts. CSM, busy timing, rapid mode changes and writes on the same
  clock are outside the verified PCM equivalence claim. In the four-operator
  vectors the mode is set one native sample before key-on.
- No measured analogue output stage or physical-chip accuracy is claimed.
