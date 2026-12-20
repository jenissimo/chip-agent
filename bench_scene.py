"""Desktop benchmark and ten-minute stress replay for the adaptive scene."""
from copy import copy
import json
from statistics import median
from time import perf_counter

from pmusic.host import ROOT
from pmusic.scenario import Project, Scene


def main():
    p = Project(ROOT / "examples/fortress/game.json")
    times = []
    for _ in range(5):
        scene = Scene(p)
        start = perf_counter()
        for block in scene.chunks(block=128):
            pass
        times.append(perf_counter() - start)
    print("assets", sum(len(data) for data, _ in p.scores) + len(p.bank),
          "log", len(json.dumps(p.events, separators=(",", ":"))),
          "music", scene.lib.pm_dir_size(), "fx", scene.lib.pm_fx_size(),
          "snapshot", len(scene.snapshot()))
    print(f"{p.frames / p.rate / median(times):.1f}x realtime, {median(times)*128e6/p.frames:.2f} us/128")
    stress = copy(p)
    stress.frames = 600*p.rate
    stress.events = stress.validate([[at+e[0], *e[1:]] for at in range(0, stress.frames, 12*p.rate)
                                     for e in p.events if e[0] < 11*p.rate])
    scene = Scene(stress)
    for _ in scene.chunks(stress.frames-2*p.rate, 2048):
        pass
    restored = Scene.restore(stress, scene.snapshot())
    assert b"".join(scene.chunks(block=127)) == b"".join(restored.chunks(block=4096))
    assert len(scene.transitions) == 201 and len(scene.rejected) == 50
    print("600s, 200 transitions, 50 cooldowns, final two seconds restored exactly")


if __name__ == "__main__":
    main()
