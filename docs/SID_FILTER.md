# SID filter

`sid_filter` is an integer two-integrator state-variable approximation evaluated
once per SID clock. It accepts centered voice signals, applies the `$15` to `$18`
registers, and returns one centered PCM value. Its state is caller-owned, has no
allocation, and reset is silent.

The filter routes each of the three voices using `$17`. Unrouted voices bypass it.
`VOICE3OFF` removes only unfiltered voice 3. `$18` combines LP, BP and HP taps,
then its four-bit volume DAC scales the normalised mixed signal.

The cutoff coefficient is rebuilt only on `$15` or `$16` writes. Filter states
keep eight fractional bits, which prevents a fractional tail from becoming an
audible fixed DC value. The 8580 uses a
near-linear control sweep from 30 Hz to 12.5 kHz. The 6581 uses a quadratic
approximation over the same range to express its low-end compression. Both use
the configured PAL or NTSC clock. Resonance controls integrator damping.

This is a stable digital approximation for game synthesis. It does not emulate
the 6581's per-chip cutoff curve, external-input bias, distortion, or analogue
gain stages. It must therefore be identified as an approximation rather than a
replacement for calibrated chip measurements. Its register map follows the
MOS 6581 data-sheet filter-control register descriptions. The source is the
MOS Technology 6581 Sound Interface Device data sheet, register table and
filter-control descriptions, pages 9–11. The analogue calibration curve is an
explicit approximation, not a copied measurement table.
