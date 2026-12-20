# NES 2A03

`native/chips/nes` is a CPU-cycle APU core for the NTSC 2A03. It accepts the
standard `$4000` through `$4017` register map and has five mask bits in pulse
1, pulse 2, triangle, noise, DMC order. DPCM bytes are supplied before
rendering through `pm_nes_memory`; the supplied byte array maps to `$8000`, is
capped at 32 KiB, and an absent byte reads as zero. The core models sample
fetch timing and output steps. It deliberately does not stall a CPU or model
its DMA arbitration.

The mixer uses integer rational pulse and TND paths followed by a slow DC
coupling state. This keeps the channel interaction nonlinear while retaining
a centered PCM output. Frame IRQ is returned by `pm_nes_status`, which clears
it as hardware status reads do. DMC IRQ stays set until `$4015` or `$4010`.

The implementation includes pulse duty, sweep's pulse-1 extra decrement,
envelopes, length and frame counters, triangle linear counter, 15-bit noise,
and DMC loop/IRQ/DAC. The full NES CPU, expansion audio, DMC DMA stalls and
the APU's analogue output stages are outside this backend.

`tests/nes_test.c` drives the public register and chip-bus APIs. It verifies
the exact same PCM for a 256-frame render and 1/17/46-frame partitions,
channel-clock progression under mute, triangle and noise counters, DMC DAC
steps and IRQ, plus both status IRQ latches. The DPCM test ROM is all `0xff`,
starts at `$c000`, and is supplied through the public `$8000` mapping. The
backend is 2A03 NTSC only. It uses the documented rational pulse and TND
curves as 31- and 203-entry per-state lookup tables, built at reset so no
division is required in the CPU-cycle audio loop.

## Tracker

[Switchyard](../examples/switchyard.pmc) starts with `chip nes ntsc`. Give each
voice or effect an instrument named exactly like its voice or effect.

- `apu lead pulse1 1` selects the first pulse and duty code 1. Both pulse
  channels accept 0..3. Nonzero volume scales the hardware volume to 1..15.
- `apu rail triangle` uses the triangle linear counter. Volume acts as a gate.
- `apu sand noise 0` selects long (0) or short (1) noise. MIDI 55..70 maps
  to period indices 15..0, saturated outside this range. The volume controls
  envelope period. Each attack uses a short hardware length.
- `dpcm latch 9 HEX` stores a one-shot sample with rate index 9. Replace HEX
  with hexadecimal bytes in one token. Use 16*n+1 bytes, maximum 4081.
  The compiler packs samples on 64-byte boundaries starting at $c000. Use
  up to 16 KiB in total. A nonzero note starts the sample from DAC level 0.
  Keep the first bits near zero to avoid a transient. The source for the
  sample in Switchyard is an original rising chirp. Supply the same bytes
  through pm_stream_memory when replaying register traces from a C host.

`python -m pmusic render examples/switchyard.pmc build/switchyard.wav --bars 1-8 --sfx latch@2`

An effect has priority over music on its lane. A score can use all five channels.
Timing follows the NTSC frame sequencer without sub-cycle bus hazards. Triangle
silence uses a gated digital approximation. The register model is suitable for
synthesis, with no claim of equivalence to a particular console's analogue stages.
