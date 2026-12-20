"""Command line for building scores, streaming live and baking audio."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import wave

from .compiler import compile_text
from .host import Player, build


def load(path):
    if path.suffix.lower() == ".pmb":
        return path.read_bytes()
    return compile_text(path.read_text(encoding="utf-8-sig"))


def bake(path, chunks, rate):
    suffix = path.suffix.lower()
    if suffix not in {".wav", ".mp3", ".flac", ".ogg"}:
        raise ValueError("choose .wav, .mp3, .flac or .ogg")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as temp:
        output = Path(temp) / ("audio" + suffix)
        raw = output.with_suffix(".wav")
        with wave.open(str(raw), "wb") as f:
            f.setparams((2, 2, rate, 0, "NONE", ""))
            for chunk in chunks:
                f.writeframesraw(chunk)
        if output != raw:
            subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", raw, output], check=True)
        output.replace(path)


def live(chunks, rate):
    cmd = ["ffplay", "-v", "error", "-nodisp", "-autoexit", "-f", "s16le",
           "-ar", str(rate), "-ch_layout", "stereo", "-i", "pipe:0"]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        try:
            for chunk in chunks:
                proc.stdin.write(chunk)
        except (BrokenPipeError, KeyboardInterrupt):
            proc.terminate()
            return
        proc.stdin.close()
        if proc.wait():
            raise ValueError("ffplay playback failed")


def span(args, data):
    if args.bars:
        first, _, last = args.bars.partition("-")
        a, b = int(first), int(last or first)
        if a < 1 or b < a:
            raise ValueError("use --bars FIRST-LAST, counting from 1")
        bpm = int.from_bytes(data[4:6], "little")
        # The sequencer advances on the first frame at or after the boundary.
        def boundary(n):
            return (n * 240 * args.rate + bpm - 1) // bpm
        return boundary(a - 1), boundary(b)
    return 0, None if args.seconds is None else round(args.seconds * args.rate)


def skip_prefix(chunks, frames):
    remaining = frames * 4
    for chunk in chunks:
        if remaining >= len(chunk):
            remaining -= len(chunk)
        else:
            yield chunk[remaining:]
            remaining = 0


def describe(path, data):
    from .inspect_score import describe as inspect
    source = path.read_text(encoding="utf-8-sig") if path.suffix.lower() == ".pm" else None
    return inspect(data, source)


def main():
    from . import __version__
    parser = argparse.ArgumentParser(prog="chipagent")
    parser.add_argument("--version", action="version", version="ChipAgent " + __version__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    from .scenario import cli as scene_cli
    scene_cli.add_arguments(sub)
    from . import studio
    studio.add_arguments(sub)
    sub.add_parser("native", help="build shared runtime")
    for cmd in ("check", "build", "play", "render", "inspect", "analyze", "stems", "trace", "expand"):
        p = sub.add_parser(cmd)
        p.add_argument("source", type=Path)
        p.add_argument("--seed", type=int, default=1)
        if cmd in ("build", "render", "stems", "expand"):
            p.add_argument("output", type=Path)
        if cmd == "build":
            p.add_argument("--target", choices=("auto", "pm01", "dmg", "playdate"), default="auto")
            p.add_argument("--allow-lossy", action="store_true", help="accept reported GBM conversions")
            p.add_argument("--freeze-seed", type=int, help="resolve one pass of music choices")
        if cmd in ("play", "render", "analyze", "stems", "trace"):
            p.add_argument("--rate", type=int, choices=(22050, 44100, 48000), default=44100)
            duration = p.add_mutually_exclusive_group(required=cmd != "play")
            duration.add_argument("--seconds", type=float)
            duration.add_argument("--bars", metavar="FIRST-LAST")
            p.add_argument("--sfx", action="append", default=[], metavar="NAME[@SECONDS]")
            if cmd not in ("stems", "trace"):
                mix = p.add_mutually_exclusive_group()
                mix.add_argument("--mute-music", action="store_true")
                mix.add_argument("--solo", metavar="VOICE")
    args = parser.parse_args()
    if args.cmd == "studio":
        return studio.run(args)
    if args.cmd == "scene":
        return scene_cli.run(args, bake, live)
    if args.cmd == "native":
        return build()
    if not 0 <= args.seed < 2**32:
        parser.error("seed must be an unsigned 32-bit integer")
    chip = expanded = None
    ext = args.source.suffix.lower()
    if args.cmd == "expand" and (ext != ".pma" or args.output.suffix.lower() != ".pm"):
        parser.error("expand takes a .pma source and a .pm output")
    if ext == ".pma" and args.cmd != "trace":
        from .composition import expand
        expanded = expand(args.source.read_text(encoding="utf-8-sig"), args.seed)
        data = compile_text(expanded)
        if args.cmd == "expand":
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(expanded, encoding="utf-8")
            return
    elif ext == ".pmc":
        from .devices import parse
        chip = parse(args.source.read_text(encoding="utf-8-sig"))
        data = chip.data
        if args.cmd == "build":
            parser.error("use trace for chip register export or render for baked audio")
    elif args.source.suffix.lower() in (".pm", ".pmb") and args.cmd != "trace":
        data = load(args.source)
    else:
        parser.error("expected .pmc input" if args.cmd == "trace" else "expected .pm, .pma, .pmb or .pmc input")

    def metadata():
        from .inspect_score import describe as inspect
        if expanded is not None:
            return inspect(data, expanded)
        if not chip:
            return describe(args.source, data)
        info = inspect(data, chip.source) | chip.metadata()
        if chip.fx:
            from collections import Counter
            info["tracker_fx"] = dict(Counter(op for group in chip.fx.values() for op in group))
        return info

    if args.cmd == "build":
        if args.target == "pm01" and data[:4] != b"PM01":
            parser.error("PM01 cannot store instrument tables. Use --target auto or plain oscillators")
        gbm = args.target in ("dmg", "playdate")
        extension = ".gbm" if gbm else ".pmb"
        if ext not in (".pm", ".pma") or args.output.suffix.lower() != extension:
            parser.error(f"build takes a .pm or .pma source and {extension} output for {args.target}")
        if gbm:
            info = metadata()
        if args.freeze_seed is not None:
            from .freeze import freeze
            data = freeze(data, args.freeze_seed)
            if gbm:
                from .inspect_score import describe as inspect
                info = inspect(data) | {"voices": info["voices"]}
        if gbm:
            from .gbm import export
            data, report = export(data, info, args.target, allow_lossy=args.allow_lossy)
            if args.freeze_seed is not None:
                report["freeze_seed"] = args.freeze_seed
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(data)
        if gbm:
            print(json.dumps(report, indent=2))
        return
    if args.cmd in ("check", "inspect"):
        if args.source.suffix.lower() == ".pmb":
            Player(data)
        if args.cmd == "inspect":
            print(json.dumps(metadata(), indent=2))
            return
        fmt = f"{type(chip).__name__} {chip.model} tracker" if chip else data[:4].decode()
        instruments = len(chip.patches) if chip else data[11]
        print(f"{fmt} {len(data)} bytes, {data[9]} voices, {data[7]} patterns, "
              f"{data[8]} SFX, {instruments} instruments")
        return
    start, frames = span(args, data)
    if frames is not None and not 0 < frames <= (2**32 - 45) // 4:
        parser.error("duration must be positive and fit a standard WAV")
    events = []
    for spec in args.sfx:
        name, _, when = spec.partition("@")
        frame = round(float(when or 0) * args.rate)
        if frame < 0 or (frames is not None and frame >= frames):
            parser.error("SFX outside render duration")
        events.append((frame, name))
    events.sort(key=lambda event: event[0])
    if chip and any(name not in {e[0] for e in chip.score.effects} for _, name in events):
        parser.error("unknown chip effect")
    if args.cmd == "trace":
        from .devices import schedule
        for at, writes in schedule(chip, args.rate, args.seed, events):
            if at >= frames:
                break
            if at >= start:
                for addr, val in writes:
                    print(at, addr, val)
        return

    def stream(mask):
        if chip:
            from .devices import chunks as device_chunks
            return skip_prefix(device_chunks(chip, args.rate, args.seed, events, mask, frames), start)
        player = Player(data, args.rate, args.seed)
        player.mask(mask)
        return skip_prefix(player.chunks(frames, events), start)

    if args.cmd == "stems" or args.solo:
        if args.source.suffix.lower() == ".pmb":
            Player(data)
        info = metadata()
        tracks = [(name, 1 << i) for i, name in enumerate(info["voices"])]
        if args.cmd == "stems":
            if info["sfx"]:
                tracks.append(("SFX", 256))
            manifest = []
            for i, (name, mask) in enumerate(tracks, 1):
                path = args.output / f"{i:02d}.wav"
                bake(path, stream(mask), args.rate)
                manifest.append(dict(file=path.name, name=name, mask=mask))
            (args.output / "tracks.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
            return
        if args.solo not in info["voices"]:
            parser.error(f"unknown voice, choose from {info['voices']}")
        chunks = stream(dict(tracks)[args.solo])
    else:
        chunks = stream(256 if args.mute_music else 511)
    if args.cmd == "play":
        live(chunks, args.rate)
    elif args.cmd == "analyze":
        from .analysis import analyze
        print(json.dumps(analyze(chunks, args.rate), allow_nan=False, indent=2))
    else:
        bake(args.output, chunks, args.rate)


def cli():
    try:
        main()
    except (ValueError, OverflowError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(f"chipagent: {exc}")


if __name__ == "__main__":
    cli()
