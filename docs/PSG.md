# Sega VDP PSG

`native/chips/psg` implements the Mega Drive VDP's PSG interface through
address `0x200`. The host clock is the master clock divided by 15. The core
performs its internal divide-by-16 and averages every constant output span in
one host step. This preserves edges that occur inside an audio frame without
expanding the work to one operation per PSG input clock.

A zero-cycle `step` only observes the present instantaneous mix. It does not
advance a divider, counter, LFSR or phase.

The 10-bit tone divisor treats register value zero as one and preserves
value one. Noise supports the `/512`, `/1024`, `/2048` master-clock modes and
the tone-2 source. The Sega VDP profile
uses a 16-bit LFSR seeded to `0x8000`, periodic feedback from bit zero, and
white-noise feedback from bits zero and three. Channel bits 0–2 mute tone
voices and bit 3 mutes noise while all clocks keep moving.

Reset selects register 3, the volume register of tone 1, and sets all four
attenuators to silent code 15. The latch, zero divisor and LFSR choices were
cross-checked with the Sega configuration in [MAME's SN76496 implementation](https://github.com/mamedev/mame/blob/master/src/devices/sound/sn76496.cpp).

Its 16 DAC codes are the conventional 2 dB table, with code 15 hard silent.
The backend emits the Sega output polarity into a signed PCM mix, so a silent
PSG is exactly zero PCM. TI SN76489-family chips vary in LFSR width, feedback
taps, zero-period behavior and output polarity. This backend is for the Sega
VDP profile and does not claim to reproduce every TI clone.

Tests cover latch/data continuation, period zero and one, 2 dB levels, mute
phase continuity, white and periodic noise, tone-2 noise source, reset and
silence. They are run by `python -m unittest discover -s tests -p test_psg.py`.
On Windows x64, 256,000 fully active output frames had a median of 11.2 ms over
nine process runs, or about 5.6 microseconds per 128-frame block. Process
startup is included, so this is a conservative regression number.
