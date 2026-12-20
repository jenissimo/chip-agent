---
name: chip-agent
description: Compose, revise, render and audition ChipAgent procedural game music, tracker scores, adaptive scenes, sample banks and sound effects. Use for ChipAgent .pm, .pma, .pmc and GBM projects.
---

Use `chipagent` or `python -m pmusic` in a ChipAgent checkout. Check `--help` for the installed commands. Preserve the user's score and write previews under build/.

1. Identify the gameplay cue, target profile, loop duration, energy and voice budget. For a specific chip start from the matching examples/zoo2 score in the repository. For adaptive music start from examples/fortress/game.json. For procedural motifs use examples/compass.pma.
2. Write a short hook and a contrasting reply. Give the kick and bass distinct attacks. Leave space for gameplay SFX. Introduce one variation at a time.
3. For a minimal .pm score save this as hook.pm.

```
tempo 120
rows 16
voice lead triangle 75
pattern hook
lead A4 . - . C5 . E5 . G5 . E5 . D5 . - .
end
play hook
sfx coin triangle 95 4 45
A5 E6 A6 . E6 -
end
```

Count cells against rows. A dot sustains and a dash cuts. Use the target format's effect table in docs/TRACKER_FX.md before adding slides or vibrato.

```sh
chipagent check hook.pm
chipagent render hook.pm build/hook.wav --seconds 8 --seed 41 --sfx coin@6
chipagent analyze hook.pm --seconds 8 --seed 41
```

Listen to the rendered cue in context, including the loop seam. Check the music for clipped frames. Compare a second seed for generative parts. Fix masking in the arrangement and render again. If audio monitoring is unavailable, state that clearly. Deliver the editable source, preview path, seed and any matching sample bank.
