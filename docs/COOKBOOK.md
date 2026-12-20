# ChipAgent cookbook

Run commands from the repository root after [installation](../README.md#first-render).

## Hear a pickup during a loop

```sh
chipagent render examples/lanterns.pm build/test.wav --seconds 8 --seed 41 --sfx coin@6
chipagent analyze examples/lanterns.pm --seconds 8 --seed 41
chipagent stems examples/lanterns.pm build/stems --seconds 8 --seed 41
```

The first render fires the cue at six seconds. The other two isolate the music. Listen for the attack of the cue and the return of the backing voices. Check clipped frames and compare the stems before changing the master gain.

## Freeze a procedural idea

```sh
chipagent expand examples/compass.pma build/compass.pm --seed 42
chipagent check build/compass.pm
chipagent build build/compass.pm build/compass.pmb
```

Edit the expanded rows to lock in a melody. Keep the original motif score and seed to regenerate it. Review probability cells separately when you need identical playback.

## Switch sound engines

```sh
chipagent render examples/overpass.pmc build/fm.wav --seconds 10
chipagent studio list --bank iron
chipagent studio build examples/iron.json build/iron --preview
```

Start with the [score for the target profile](../examples/zoo2). Preserve the chip channel layout. For sample tracks ship the generated GBM and its matching bank together. Sample indices depend on bank order.

## Test game transitions

```sh
chipagent scene play examples/fortress/game.json
chipagent scene render examples/fortress/game.json build/scene.wav
```

Listen across state changes. A short shared motif helps a new arrangement sound like the same location. Use an MP3 extension for a shareable FFmpeg export. Keep the WAV for editing and loop checks.
