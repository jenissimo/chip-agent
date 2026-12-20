"""Compile the recorded studio arrangement, then check encoded note starts.

The JSON owns the arrangement. GBM rows are generated, never rewritten by
hand. Simultaneous percussion can be baked as layers; optional melodic
collisions are listed explicitly in the audit beside the generated project.
"""
import json
import math
import os
import struct
import subprocess
from pathlib import Path

from pmusic.gbm_core.bank import import_bank, encode_bank
from pmusic.gbm_core.encoder import encode_song, new_instrument


def decoded_notes(blob):
    u16 = lambda at: struct.unpack_from('<H', blob, at)[0]
    voices, rows, orders = blob[7], blob[3], blob[4]
    directory, order_at = u16(10), u16(8)
    notes = []
    for order in range(orders):
        for lane in range(voices):
            pattern = blob[order_at + order * voices * 2 + lane]
            transpose = blob[order_at + order * voices * 2 + voices + lane]
            if transpose >= 128:
                transpose -= 256
            at, row, inst = u16(u16(directory + lane * 2) + pattern * 2), 0, None
            while row < rows:
                b = blob[at]; at += 1
                if 0xC0 <= b < 0xE0:
                    inst = b - 0xC0; b = blob[at]; at += 1
                elif b == 0xF0:
                    inst = blob[at]; b = blob[at + 1]; at += 2
                fx = []
                while 0xE0 <= b <= 0xEF or b == 0xF1:
                    cmd = blob[at] if b == 0xF1 else b & 15
                    if b == 0xF1:
                        at += 1
                    fx.append((cmd, blob[at])); at += 1
                    b = blob[at]; at += 1
                if b < 0x60:
                    notes.append(dict(step=order * rows + row, lane=lane,
                                      midi=b + 24 + transpose, inst=inst, fx=fx))
                row += 1 + (b & 63) if 0x80 <= b < 0xC0 else 1
    return sorted(notes, key=lambda n: (n['step'], n['lane']))


def compile_port(directory, outdir, mixes):
    with open(os.path.join(directory, 'port.json'), encoding='utf-8') as f:
        port = json.load(f)
    samples = import_bank(directory, rate=0)
    metas = {s['name']: s for s in port['bank']}
    for sample in samples:
        meta = metas[sample['name']]
        if not meta['sustain']:
            # No caller can read past its next retrigger plus the bounded
            # release overlap. Keep two guard samples for interpolation.
            limit = math.ceil(meta['maxLife'] * sample['rate']) + 2
            sample['pcm8'] = sample['pcm8'][:limit]
    bank = encode_bank(samples)
    raw_size = len(bank)
    names = [s['name'] for s in samples]
    identity = struct.unpack_from('<I', bank, 8)[0]
    os.makedirs(outdir, exist_ok=True)
    results = {}
    (outdir / "studio.gbank").write_bytes(bank)
    for name, source in port['songs'].items():
        if not name.isascii() or not name.replace("_","").isalnum():
            raise ValueError("invalid song name")
        settings = mixes.get(name,{})
        mix_gain = settings.get("mix_gain",1)
        lane_gains = settings.get("lane_gains",[1]*8)
        s = dict(format="gbm-song", version=4, name="Studio "+name, rows=16, loop=0,
                 grooves=[[6]], voices=8, filter=dict(cutoff=255,resonance=0,mode=1),
                 instruments=[], tables=[], waves=[], patterns=[], orders=[], sfx=[])
        s['tickRate'] = source['bpm'] * 4 * 6 / 60
        s['mixGain'] = mix_gain
        s['sampleBank'] = dict(count=len(samples), hash=identity)
        rows = [[{} for _ in range(source['steps'])] for _ in range(8)]
        instruments = {}
        for e in source['selected']:
            sample = e['sample']
            if sample not in instruments:
                m = metas[sample]
                # PCM is peak-normalised to -1 dB. Recover the studio's
                # pre-normalisation level and its measured stem mix gain.
                gain = m['rawPeak'] / (10 ** (-1 / 20)) * source['stemGains'][e['stem']] * e['velocityMax'] / (0.23 * 2 * 0.3536)
                gain *= lane_gains[e['lane']]
                instruments[sample] = len(s['instruments'])
                s['instruments'].append(dict(new_instrument('pulse',sample), osc='sample',
                    sample=names.index(sample), volume=15, release=m['release'], mixGain=gain, envPace=0))
            volume = max(1, min(15, round(15 * e['gain'] / e['velocityMax'])))
            cell = dict(note=round(e['note']) - 24, inst=instruments[sample],
                        fx=[dict(cmd=5, val=volume << 4)])
            duration = e.get('d')
            if duration and (e['sustain'] or e['inst'] in ('G.chug', 'G.scrape')):
                ticks = max(1, round(duration * s['tickRate']))
                if ticks < 255:
                    cell['fx'].append(dict(cmd=10, val=ticks + 1))
            rows[e['lane']][e['step']] = cell
        for bar in range(source['bars']):
            patterns = []
            for lane in rows:
                cells = lane[bar * 16:(bar + 1) * 16]
                s['patterns'].append(dict(cells=cells))
                patterns.append(len(s['patterns']) - 1)
            s['orders'].append(dict(pat=patterns, tr=[0] * 8))
        blob = encode_song(s)
        decoded = decoded_notes(blob)
        expected = [(e['step'], e['lane'], round(e['note'])) for e in source['selected']]
        actual = [(e['step'], e['lane'], e['midi']) for e in decoded]
        if expected != actual:
            raise ValueError(name + ': encoded notes differ from the recorded arrangement')
        length_checks = 0
        for e, decoded_event in zip(source['selected'], decoded):
            if e['sustain'] and e.get('d') and e['d'] * s['tickRate'] < 254:
                cut = next(v for c, v in decoded_event['fx'] if c == 10)
                if abs((cut - 1) / s['tickRate'] - e['d']) > 60 / source['bpm'] / 4:
                    raise ValueError(name + ': gate differs by more than a row')
                length_checks += 1
        audit = dict(name=name, bpm=source['bpm'], tickRate=s['tickRate'], rows=source['steps'],
                     notes_checked=len(actual), lengths_checked=length_checks,
                     layered_events=sum(len(e.get('layers', [])) for e in source['selected']),
                     dropped=source['dropped'], bank_bytes=raw_size, mix_gain=mix_gain,
                     lane_gains=lane_gains)
        (outdir/f"{name}.gbm").write_bytes(blob)
        for suffix, data in (("gbm.json", s), ("audit.json", audit)):
            (outdir/f"{name}.{suffix}").write_text(json.dumps(data, indent=1),encoding="utf8")
        results[name] = audit
        print(f"{name}: {len(blob)} bytes, {len(actual)} notes, {length_checks} gates checked")
    return results


from .host import ROOT

STUDIO = ROOT / "studio"


BANKS = ("presets", "rock", "iron", "prism", "velvet")


def add_arguments(sub):
    p = sub.add_parser("studio", help="offline instruments and hybrid GBM4 tracks")
    variants = p.add_subparsers(dest="action", required=True)
    listing = variants.add_parser("list", help="show named synth presets")
    listing.add_argument("--bank", choices=BANKS, default="presets")
    bank = variants.add_parser("bank", help="generate WAVs, manifest and a GBK1 bank")
    bank.add_argument("output", type=Path)
    bank.add_argument("--only", help="comma-separated preset names")
    source = bank.add_mutually_exclusive_group()
    source.add_argument("--bank", choices=BANKS, default="presets")
    source.add_argument("--rock", dest="bank", action="store_const", const="rock", help="alias for --bank rock")
    bank.add_argument("--rate", type=int, choices=(16384,22050,44100), default=22050)
    song = variants.add_parser("build", help="compile a hybrid JSON score or trusted Studio CJS module")
    song.add_argument("source", type=Path)
    song.add_argument("output", type=Path)
    song.add_argument("--preview", action="store_true", help="also render one loop per song")


def generate(out, bank="presets", only=None, rate=22050):
    if bank not in BANKS:
        raise ValueError("expected bank " + ", ".join(BANKS))
    cmd = ["presets.cjs","--out"] if bank=="presets" else ["samples.cjs",STUDIO/f"banks/{bank}.cjs"]
    subprocess.run(["node",STUDIO/cmd[0],cmd[1],out,"--rate",str(rate),
                    *(["--only",only] if only else [])],check=True)
    samples = import_bank(out, rate=0)
    blob = encode_bank(samples)
    (out/"studio.gbank").write_bytes(blob)
    return {s["name"]:i for i,s in enumerate(samples)}, struct.unpack_from("<I",blob,8)[0]


def hybrid(source, out):
    """One lane per instrument. Resolve samples by name, never by a guessed index."""
    from .compiler import _note
    score = json.loads(source.read_text(encoding="utf-8-sig"))
    lanes = score["lanes"]
    samples = [name for name in lanes if not name.startswith("@")]
    if not samples or not 1 <= len(lanes) <= 8:
        raise ValueError("expected 1..8 lanes including a sample")
    bank = score.get("bank","presets")
    ids, identity = generate(out,bank=bank,only=",".join(samples))
    if ids.keys()!=set(samples):
        raise ValueError("unknown bank instrument")
    song = dict(format="gbm-song", version=4, name=source.stem, rows=16, loop=0,
                grooves=[[6]], voices=len(lanes), tickRate=score["bpm"]*.4,
                mixGain=score.get("gain",1), instruments=[], tables=[], waves=[],
                patterns=[], orders=[], sfx=[], sampleBank=dict(count=len(ids), hash=identity))
    for name, vol in lanes.items():
        if type(vol) is not int or not 0 <= vol <= 15:
            raise ValueError(f"{name}: volume must be 0..15")
        osc = "sample" if name in ids else name[1:]
        if name not in ids and osc not in ("pulse","triangle","saw","noise"):
            raise ValueError(f"unknown oscillator {name}")
        ins = dict(new_instrument("pulse",name), osc=osc, volume=vol, envPace=0)
        if name in ids:
            ins.update(sample=ids[name],release=5)
        song["instruments"].append(ins)
    patterns = {}
    for bar in score["play"]:
        lines = score["patterns"][bar]
        if lines.keys()-lanes.keys():
            raise ValueError(f"unknown lane in {bar}")
        order = []
        for i,name in enumerate(lanes):
            line = lines.get(name,"-").split()
            key = (i,tuple(line))
            if key not in patterns:
                if len(line)>16:
                    raise ValueError(f"{bar}/{name}: expected at most 16 cells")
                cells = []
                for row,token in enumerate(line,1):
                    note, chance = _note(token,row)
                    if chance!=100 or note not in (0,255) and not 24<=note<=119:
                        raise ValueError(f"{bar}/{name}: expected a fixed note C1..B8")
                    cells.append({} if not note else {"note":-1} if note==255 else dict(note=note-24,inst=i))
                patterns[key] = len(song["patterns"])
                song["patterns"].append(dict(cells=cells+[{} for _ in range(16-len(cells))]))
            order.append(patterns[key])
        song["orders"].append(dict(pat=order,tr=[0]*len(lanes)))
    blob = encode_song(song)
    (out/(source.stem+".gbm")).write_bytes(blob)
    (out/(source.stem+".gbm.json")).write_text(json.dumps(song,indent=1),encoding="utf8")
    return [source.stem]


def run(args):
    if args.action == "list":
        if args.bank == "presets":
            subprocess.run(["node",STUDIO/"presets.cjs","--list"],check=True)
        else:
            subprocess.run(["node",STUDIO/"samples.cjs",STUDIO/f"banks/{args.bank}.cjs","--list"],check=True)
        return
    out = args.output.resolve()
    out.mkdir(parents=True,exist_ok=True)
    if args.action == "bank":
        generate(out,args.bank,args.only,args.rate)
        return
    source = args.source.resolve()
    if source.suffix == ".cjs":
        subprocess.run(["node",STUDIO/"export_tracker.cjs",source,out/"events.json"],check=True)
        subprocess.run(["node",STUDIO/"prepare_tracker.cjs",out/"events.json",out/"bank"],check=True)
        mix = source.with_suffix(".mix.json")
        names = compile_port(out/"bank",out,json.loads(mix.read_text()) if mix.exists() else {})
    elif source.suffix == ".json":
        try:
            names = hybrid(source,out)
        except (KeyError, TypeError, AttributeError) as err:
            raise ValueError(f"invalid hybrid score {source.name}: {err}") from err
    else:
        raise ValueError("expected .json or .cjs")
    if args.preview:
        from pmusic.gbm_core import build
        build.main()
        for name in names:
            subprocess.run([build.OUT,out/(name+".gbm"),out/(name+".wav"),"--rate","44100",
                            "--bank",out/"studio.gbank","--loops","1"],check=True)
