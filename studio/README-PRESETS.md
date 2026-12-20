# Studio presets

`presets.cjs` is the compact bridge from the offline Studio synthesizer to a
tracker sample bank. It creates PCM WAV files and a `bank.json` manifest with
root MIDI note, actual sample rate, length, peak, loudness and loop points.

```powershell
node studio/presets.cjs --list
node studio/presets.cjs --out build/studio-presets --rate 22050
node studio/presets.cjs --out build/guitar-kit --only guitar_chug,guitar_lead,kick_punch
```

The supplied families are `guitar`, `bass`, `drum` and `synth`. The source of
each preset is intentionally visible in `presets.cjs`. For example, changing
`click`, `f0`, `f1` or `d` on `kick_punch` makes a new kick while preserving the
bank and metadata contract. Use 22050 Hz for a compact Playdate bank and 44100
Hz when preparing high-bandwidth material for later conversion.

For a full 21-instrument techno-rock bank, use the recovered original module.

```powershell
node studio/samples.cjs studio/banks/rock.cjs build/rock-bank --rate 22050
```
