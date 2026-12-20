# OPL2 and OPL3

`native/chips/opl` is an original C++17 register synthesizer. It accepts YM3812 registers at addresses `0x000..0x0ff`
and YMF262 registers at `0x000..0x1ff`. The backend exposes OPL2 as model 3812
at 3.579545 MHz and OPL3 as model 262 at 14.318180 MHz. Their sample holds are
72 and 288 source clocks, respectively, which both produce about 49.7 kHz.

Zero-initialize `PMOplState`, construct it on the control thread, attach it to
`PMChipBus`, then destroy it after audio stops. The backend allocates its state only at construction. `step` integrates existing sample holds and
does not allocate. Mute bits 0–8 cover OPL2 channels and bits 0–17 OPL3 channels.
Every channel is still evaluated while muted so phase, envelopes and feedback
keep moving. If OPL3 mode is enabled and the corresponding bit of register
`0x104` links a four-operator pair, muting either member mutes both members.
Unlinked neighbouring channels remain independent.

OPL2 is mono. OPL3 uses the chip's A/B/C/D lanes and folds A+C to left and B+D
to right with a factor of one half. Register `0x105` enables OPL3 mode. The
implementation supports operator, waveform, key, rhythm, four-operator,
pan and status behavior. Timer A/B and IRQ flags are polled through pm_opl_read.
See [validation and limits](FM_PARITY.md).

`tests/opl_test.cpp` verifies OPL2 note output, OPL2 bank rejection, reset,
rhythm and waveform registers, OPL3 upper-bank addressing and lane panning,
mute behavior, and deterministic PCM across uneven calls. It is run with
`python -m unittest discover -s tests -p test_opl.py`.
