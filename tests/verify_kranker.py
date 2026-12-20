"""Check the Rev. B native demo capture against the desktop PM01 renderer."""
from array import array
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pmusic.__main__ import bake
from pmusic.host import BUILD, Player


def profile_reference(score, frames):
    # Rev. B audio comes in 256-frame callbacks. The benchmark restarts
    # Lanterns at each phase boundary and triggers on rounded-up blocks.
    phase = ((4 * 44100 + 255) // 256) * 256
    if frames < phase * 3:
        raise ValueError("incomplete benchmark")
    for count in range(3):
        events = [((i * 22050 + 255) // 256 * 256, name)
                  for i in range(8) for name in ("coin", "step")[:count]]
        yield from Player(score, 44100, 41).chunks(phase, events)
    yield bytes((frames - phase * 3) * 4)


def main():
    profile = "--profile" in sys.argv
    pcm = array("f", (BUILD / ("profile.f32le" if profile else "kranker.f32le")).read_bytes())
    score_path, = (Path(sys.argv[1]) / "music").glob("*.pmb")
    score = score_path.read_bytes()
    frames = len(pcm) // 2
    chunks = profile_reference(score, frames) if profile else Player(score, 44100, 41).chunks(frames)
    reference = array("h", b"".join(chunks))
    if len(reference) != len(pcm) or frames < 220500 or not any(reference):
        raise ValueError("incomplete or empty recording")
    # Kranker's mixer outputs floats with half the native amplitude.
    delta = max(abs(v * 65536 - expected) for v, expected in zip(pcm, reference))
    if delta:
        raise ValueError(f"peak error {delta} int16 units after mixer compensation")
    output = array("h", (round(v * 32768) for v in pcm))
    destination = "kranker.wav" if score_path.stem == "lanterns" else f"kranker-{score_path.stem}.wav"
    bake(BUILD / ("profile.wav" if profile else destination), [output.tobytes()], 44100)
    print(f"{frames} frames match at mixer gain 0.5")


if __name__ == "__main__":
    main()
