# OPL tracker

Start a chip score with `chip opl2` or `chip opl3`. It retains ordinary PM
`voice`, `pattern`, `play` and `sfx` blocks, then assigns each voice a fixed
hardware lane with `route name ch1`. OPL3 also permits `ch10` through `ch18`.
Effects use `sfxroute` and mask bit 256.

`opl name 2|4 feedback pan` declares a patch. Four operators require OPL3 and
start on channels 1, 2, 3, 10, 11 or 12 because they reserve the channel three
positions higher. `op` takes patch name, operator number, multiplier, total
level, attack, decay, sustain, release and waveform. Levels are 0..63, rate
fields 0..15 and waveform 0..7. Patch registers are sent once per lane. Notes
then send frequency, key state and the carrier level.

`raw row address value` writes a register on a one-based tracker row. It is
for rhythm and special controls. OPL2 rejects bank-one addresses. OPL3 enables
its extended register mode and all declared four-operator pairs before row
zero. Every tracker row enters the plan, including empty rows. The shared host
must separate a same-frame OPL key off/on by one millisecond. `cathedral.pmc`
contains an original OPL3 four-operator choir, stereo bell and seal effect.
The tracker has no automatic allocation or inferred percussion patches.
