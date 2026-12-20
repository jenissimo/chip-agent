# ChipAgent

For music and SFX, follow [the composition skill](skills/chip-agent/SKILL.md) and [cookbook](docs/COOKBOOK.md). Keep editable scores with the project. Place generated audio, banks and binaries under build/.

For engine changes, use `python -m pmusic` from the checkout. Run `python -m unittest discover -s tests` and `python pmusic/gbm_core/test.py`. Check the relevant demo on changes to rendering. Review allocations, voice limits and block boundaries in audio callbacks. Preserve deterministic seeded playback. Report device measurements separately from host estimates.

Use trusted inputs for executable Studio modules. Keep machine-specific paths, SDKs, captures and generated players out of source control.
