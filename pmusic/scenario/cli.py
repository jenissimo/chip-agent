"""Replay, inspect or export a complete game scenario."""
from copy import copy
import json
from . import Project, Scene


def add_arguments(sub):
    from pathlib import Path
    p = sub.add_parser("scene", help="versioned game audio and event log")
    p.add_argument("action", choices=("inspect", "play", "render", "stems", "branches"))
    p.add_argument("source", type=Path)
    p.add_argument("output", type=Path, nargs="?")


def branch(p, path):
    """Exercise an edge via its shortest graph prefix. Verify actual decisions."""
    test = copy(p)
    log = []
    row = 0
    target = [p.sections[0]]
    def frame(index):
        return (index*15*p.rate + p.bpm-1)//p.bpm
    for i in path:
        src, dst, param, low, high, up, _, hold, grid = p.edges[i]
        at = frame(row) + 1
        # First clear competing latches of this section, then request our edge.
        for other in p.edges:
            if other[0] == src and other[2] != param:
                log.append([at, "set", p.params[other[2]], other[3] if other[5] else other[4]])
        log.append([at, "set", p.params[param], high if up else low])
        row = ((row + max(hold, 1) + grid-1)//grid)*grid
        target.append(p.sections[dst])
    test.frames = frame(row + 16)
    test.events = test.validate(log)
    return test, target


def run(args, bake, live):
    p = Project(args.source)
    out, action = args.output, args.action
    if (action in ("inspect", "play")) != (out is None):
        raise ValueError("provide output only for render, stems and branches")
    scene = Scene(p)
    paths, unreachable = p.paths()
    if action == "play":
        return live(scene.chunks(), p.rate)
    if action in ("inspect", "render"):
        from ..analysis import analyze
        if out:
            bake(out, scene.chunks(), p.rate)
        else:
            audio = analyze(scene.chunks(), p.rate)
        result = dict(project=f"{p.id:08x}", rate=p.rate, frames=p.frames, bpm=p.bpm,
                      sections=p.sections, voices=p.voices, effects=p.effects, edges=len(p.edges),
                      transitions=scene.transitions, rejected=scene.rejected,
                      unreachable=unreachable, snapshot_bytes=len(scene.snapshot()))
        if not out:
            result["measurements"] = audio
    else:
        out.mkdir(parents=True, exist_ok=True)
        result = {"tracks": [], "unreachable": unreachable}
        if action == "stems":
            for kind, names in (("music", p.voices), ("fx", p.effects)):
                for index, name in enumerate(names):
                    track = Scene(p, 1<<index if kind == "music" else 0, 1<<index if kind == "fx" else 0)
                    file = f"{kind}-{index+1:02}.wav"
                    bake(out/file, track.chunks(), p.rate)
                    result["tracks"].append(dict(name=name, file=file))
        else:
            for i, path in sorted(paths.items()):
                test, expected = branch(p, path)
                track = Scene(test)
                file = f"edge-{i+1:02}.wav"
                bake(out/file, track.chunks(), p.rate)
                visited = [name for _, name in track.transitions]
                result["tracks"].append(dict(file=file, edge=i, path=path, events=test.events,
                    transitions=track.transitions, reached=visited[:len(expected)] == expected))
        (out / "manifest.json").write_text(json.dumps(result, indent=2), encoding="utf8")
    print(json.dumps(result, indent=2))
