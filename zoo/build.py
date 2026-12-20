"""Package a local, offline Chip Zoo. No Python server is needed after the build."""
import base64
from array import array
import json
import math
from pathlib import Path
import subprocess
import sys
import wave

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from pmusic.gbm_core import build as gbm_build
from pmusic.gbm_core.encoder import encode_song, FX, FX2
from pmusic import devices
from pmusic.score import cell
from pmusic.scenario import Project
from web import build as web

OUT = ROOT / "build/zoo"
TEMP = ROOT / "build/zoo2-pcm"
RATE = 44100
PAIRS = [
    ("sid6581", "SID 6581", "Commodore 64", "frog", "#bbf976", "Brass Tacks", "Dirty funk", "Tar Pit", "Sludge"),
    ("genesis", "YM2612 + PSG", "Mega Drive", "tiger", "#ff9e60", "Chrome Rush", "Speed funk", "Black Reef", "Electro dub"),
    ("nes", "2A03", "Nintendo NES", "bunny", "#ff92ab", "Kite Club", "Ska", "Wolf Run", "Boss battle"),
    ("dmg", "DMG-01", "Game Boy", "bear", "#c8e886", "Comet Run", "Chip rock", "Honey Dip", "Swing jazz"),
    ("sid8580", "SID 8580", "Commodore 64C", "owl", "#91ddff", "Star Relay", "Trance", "Silk Steps", "Two-step"),
    ("psg", "SN76489 PSG", "Sega PSG", "duck", "#ffcf67", "Taffy Town", "Ragtime", "Rat Race", "Skate punk"),
    ("opl2", "YM3812", "AdLib · OPL2", "cat", "#ffa374", "Brick Dust", "Breakbeat", "Lava Rail", "Metal"),
    ("opl3", "YMF262", "Sound Blaster · OPL3", "bat", "#c7a2ff", "Rain Line", "Liquid DnB", "Peach Soda", "Disco pop"),
    ("playdate", "GBM2", "Playdate", "panda", "#ffe15a", "Glass Tide", "UK garage", "Chrome Cat", "Jungle"),
]
TRACKS = [(k+suffix, a[j], chip, system, a[j+1], animal, color)
          for k,chip,system,animal,color,*a in PAIRS for j,suffix in [(0,""),(2,"2")]]
GB = {
    "dmg": ["Rocket","Power Arp","Kick Bass","Noise Kit"],
    "dmg2": ["Reed","Comp","Upright","Brush Kit"],
    "playdate": ["Glass","Echo","Keys L","Keys R","Sub","Kick","Clap","Shaker"],
    "playdate2": ["Razor","Answer","Strings","Acid Bass","Kick","Snare","Breaks","Ride"],
}


def gb_rows(song, names):
    labels = {n:k for d in (FX,FX2) for k,n in d.items()}
    notes, cmds, times = [[] for _ in names], [], []
    groove = song["grooves"][0]
    ticks = 0
    for order in song["orders"]:
        for row in range(16):
            line = []
            times.append(ticks / 59.7275)
            ticks += groove[len(cmds) % len(groove)]
            for i,pat in enumerate(order["pat"]):
                c = song["patterns"][pat]["cells"][row]
                n = c.get("note")
                notes[i].append(0 if n is None else 255 if n < 0 else n+24+order["tr"][i])
                for f in c.get("fx",[]):
                    line.append(f"{names[i]} {labels[f['cmd']]} {f['val']:02X}")
            cmds.append(line)
    return notes, cmds, times, round(15*59.7275*len(groove)/sum(groove))


def b64(data):
    return base64.b64encode(data).decode()


def scene_wasm():
    # Pack the same validated resource graph as the desktop director.
    p = Project(ROOT / "examples/fortress/game.json")
    declarations, calls = [], []
    def resource(name, blob):
        declarations.append(f"static const unsigned char {name}[]={{" + ",".join(map(str,blob)) + "};")
        return f"{name},sizeof({name})"

    def numbers(values):
        return ",".join(map(str, values))

    calls.append(f"pm_dir_init(&d,{p.rate},{p.seed})")
    for i,(blob,mask) in enumerate(p.scores):
        calls.append(f"pm_dir_add(&d,{resource(f's{i}',blob)},{mask})")
    calls.extend(f"pm_dir_edge(&d,{numbers(edge)})" for edge in p.edges)
    calls.append("pm_dir_start(&d)")
    calls.append(f"pm_fx_init(&f,{resource('bank',p.bank)},{p.rate},{p.seed ^ 0x9e3779b9}u)")
    for i,(settings,layers) in enumerate(p.fx):
        calls.append(f"pm_fx_add(&f,{numbers(settings)})")
        for name,*args in layers:
            calls.append(f"pm_fx_layer(&f,{i},{json.dumps(name.decode())},{numbers(args)})")
    calls.append("pm_fx_start(&f)")
    (TEMP/"fortress.h").write_text("\n".join(declarations) +
        "\nint begin(void){ return " + " &&\n".join(calls) + "; }\n")
    dest = TEMP/"fortress.wasm"
    native = ROOT / "native"
    subprocess.run([web.executable("clang"), "--target=wasm32","-std=c99","-O3","-nostdlib",
                    "-Wl,--no-entry","-Wl,--strip-all","-Wl,--export-memory",
                    *["-Wl,--export="+s for s in ("begin","command","render","section")],
                    "-I", ROOT/"web/include", "-I", native, "-I", TEMP, HERE/"live.c",
                    ROOT/"web/runtime.c", *(native / f for f in ("pm.c","pm_state.c","scene.c",
                    "director/director.c","layers/layers.c")), "-o",dest],check=True)
    return b64(dest.read_bytes())


def gb_wasm():
    dest = TEMP/"gbm.wasm"
    core = ROOT/"pmusic/gbm_core/core"
    subprocess.run([web.executable("clang"), "--target=wasm32", "-O3", "-nostdlib",
                    "-Wl,--no-entry", "-Wl,--strip-all", "-Wl,--export-memory",
                    "-Wl,--export=load_song", "-Wl,--export=render_block", "-Wl,--export=blob",
                    "-I", ROOT/"web/include", "-I", core, HERE/"gbm.c",
                    *(core/name for name in ("chip.c","gbm.c","gbapu.c","vox.c")), "-o",dest],check=True)
    return b64(dest.read_bytes())


def wasm(device):
    chips = ROOT / "native/chips"
    sources = ["stream.c", "pm_chip.c"]
    exports = ["pm_stream_init", "pm_stream_render", "pm_stream_size"]
    flags = []
    if device == "nes":
        sources.append("nes/nes.c")
        flags.append("-DPM_NES")
        exports.append("pm_stream_memory")
    else:
        sources.extend(["sid/sid.c", "sid/sid_filter.c"])
    dest = TEMP / (device + ".wasm")
    subprocess.run([web.executable("clang"), "--target=wasm32", "-std=c99", "-O3", "-nostdlib",
                    "-Wl,--no-entry", "-Wl,--strip-all", "-Wl,--export-memory", "-Wl,--export=__heap_base",
                    "-Wl,--initial-memory=262144", *flags, *["-Wl,--export=" + x for x in exports],
                    "-I", ROOT / "web/include", ROOT / "web/runtime.c", ROOT / "native/pm.c",
                    *(chips / name for name in sources), "-o", dest], check=True)
    return b64(dest.read_bytes())


def lossless(pcm):
    # Keep the exact mono representation where possible. FLAC decodes locally.
    a = array("h", pcm)
    mono = a[::2] == a[1::2]
    result = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "s16le", "-ar", str(RATE),
                             "-ac", "1" if mono else "2", "-i", "-", "-f", "flac", "-"],
                            input=a[::2].tobytes() if mono else pcm, capture_output=True, check=True)
    return b64(result.stdout)


def package(spec, modules):
    key, title, chip, system, genre, animal, color = spec
    path = ROOT / "examples/zoo2" / (key + (".gbm.json" if key in GB else ".pmc"))
    source = path.read_text(encoding="utf8")
    extra = {}
    if key in GB:
        song = json.loads(source)
        names = GB[key]
        notes, cmds, extra["times"], bpm = gb_rows(song, names)
        blob = encode_song(song, names=True)
        effect = song["sfx"][0]["name"]
        (TEMP / (key+".gbm")).write_bytes(blob)
        def audio(mask):
            file = TEMP / "gb.wav"
            opts = ["--sfx","0"] if mask == 256 else ["--mute",str((~mask)&255),"--loops","1"]
            subprocess.run([gbm_build.OUT, TEMP/(key+".gbm"), file, "--rate",str(RATE),*opts],
                           check=True, stdout=subprocess.DEVNULL)
            with wave.open(str(file)) as w:
                assert w.getnchannels() == 2 and w.getframerate() == RATE
                return w.readframes(w.getnframes())
        extra["gbm"] = b64(blob)
        extra["module"] = modules["gbm"]
    else:
        dev = devices.parse(source)
        names, score = dev.names, dev.score
        assert score.rows == 16 and len(score.effects) == 1, key
        bpm = score.bpm
        effect = score.effects[0][0]
        frames = math.ceil(RATE * 240 * len(score.orders) / bpm)
        rows = [(p,r) for p,_ in score.orders for r in range(16)]
        notes = [[cell(score,p,i,r)[0] for p,r in rows] for i in range(len(names))]
        cmds = [[f"{name} {op.upper()} {' '.join(map(str,args))}"
                 for i,name in enumerate(names) for op,args in dev.fx.get((p,i,r),{}).items()]
                for p,r in rows]
        for line in cmds:
            line.sort(key=lambda cmd: cmd.split()[1] in ("VOL","WAVE","CUT"))
        if dev.model in (6581,8580,203):
            plan = []
            for at, writes in devices.schedule(dev,RATE,41,[]):
                if at >= frames: break
                plan.extend([at,a,b] for a,b in writes)
            extra.update(module=modules["nes" if dev.model==203 else "sid"], model=dev.model,
                         clock=dev.clock, plan=plan, rom=b64(getattr(dev,"memory",None) or b""),
                         bits=[dev.patches[n][0] if dev.model==203 else i for i,n in enumerate(names)])
        def audio(mask):
            return b"".join(devices.chunks(dev,RATE,41,[(0,effect)] if mask==256 else [],mask,
                                           RATE if mask==256 else frames))
    pcm = audio(511)
    frames = len(pcm)//4
    values = array("h",pcm)
    peak = max(map(abs,values))
    rms = math.sqrt(sum(v*v for v in values)/len(values))
    if not 0 < peak < 32767: raise ValueError(f"silent or clipped mix {key}")
    fx = audio(256)
    fxpeak = max(map(abs,array("h",fx)))
    if not fxpeak: raise ValueError(f"silent effect {key}")
    gain = round(min(23500/peak,3700/rms),4)
    print(key, frames, peak, round(rms), fxpeak, gain, flush=True)
    with wave.open(str(TEMP / (key+".wav")), "wb") as w:
        w.setparams((2,2,RATE,0,"NONE","")); w.writeframes(pcm)
    if "module" not in extra:
        extra["layers"] = [lossless(pcm)]
        for i in range(len(names)):
            part = audio(1<<i)
            if len(part) != len(pcm) or not any(part): raise ValueError(f"{key} bad stem {names[i]}")
            extra["layers"].append(lossless(part))

    return dict(key=key, title=title, chip=chip, system=system, genre=genre, animal=animal, color=color,
                bpm=bpm, cmds=cmds, voices=names, notes=notes, effect=effect, frames=frames, source=source,
                filename=path.name, gain=gain, fxgain=round(10000/fxpeak,4), fx=lossless(fx), **extra)


def main():
    TEMP.mkdir(parents=True,exist_ok=True)
    OUT.mkdir(parents=True,exist_ok=True)
    modules = {name:wasm(name) for name in ("sid","nes")}
    modules["gbm"] = gb_wasm()
    if not sys.argv[1:] or GB.keys() & set(sys.argv): gbm_build.main()
    unknown = set(sys.argv[1:]) - {t[0] for t in TRACKS}
    if unknown: raise ValueError(f"unknown tracks {unknown}")
    for spec in TRACKS:
        if sys.argv[1:] and spec[0] not in sys.argv: continue
        item = package(spec, modules)
        (TEMP / (spec[0]+".json")).write_text(json.dumps(item,ensure_ascii=False,separators=(",",":")),encoding="utf8")
    if all((TEMP/(t[0]+".json")).exists() for t in TRACKS): assemble()


def assemble():
    text = (HERE/"index.html").read_text(encoding="utf8")
    for name in ("style.css","art.js","app.js","synth.js","live.js"):
        text = text.replace("@@"+name+"@@",(HERE/name).read_text(encoding="utf8"))
    text = text.replace("@@licenses@@", (ROOT/"LICENSE").read_text(encoding="utf8"))
    text = text.replace("@@scene@@",scene_wasm())
    data = ",".join((TEMP/(t[0]+".json")).read_text(encoding="utf8") for t in TRACKS)
    (OUT/"index.html").write_text(text.replace("@@tracks@@",data.replace("</","<\\/")),encoding="utf8")


if __name__ == "__main__":
    main()
