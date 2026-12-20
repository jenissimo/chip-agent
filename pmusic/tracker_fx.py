"""Chip tracker commands. Static validation and bounded sub-row scheduling."""
from math import sin, tau
from .compiler import _note, WAVES
from .score import cell

# One tracker tick is 1/6 of a row. Substeps smooth pitch without changing tempo.
SUB = 4
ROW = 6 * SUB
LIMITS = {
    "drop": ((1, 96), (1, 96)), "glide": ((1, 127), (1, 96)),
    "vib": ((1, 400), (2, 96)), "arp": ((-48, 48), (-48, 48)),
    "cut": ((1, 384),), "retrig": ((1, 96), (1, 32)),
    "delay": ((0, 5),), "vol": ((0, 100),), "wave": ((0, 3),)
}


class Retrigger(int):
    """New attack on a generated (potentially out-of-range) pitch."""


class Bend(float):
    """MIDI pitch update on a held note, without a new gate."""


def extract(source):
    lines, commands, inside = source.splitlines(), [], False
    for i, line in enumerate(lines):
        words = line.partition("//")[0].split()
        if not words:
            continue
        if inside or words[0] in ("pattern", "sfx", "instrument"):
            inside = words[0] != "end"
        elif words[0] == "fx":
            commands.append((i+1, words[1:]))
            lines[i] = ""
    return "\n".join(lines), commands


def compile_fx(chip, mapping, commands):
    fx = {}
    for line, tokens in commands:
        try:
            if len(tokens) < 5:
                raise ValueError("expected fx PATTERN VOICE ROW COMMAND ARGS")
            pat, name, row, op, *args = tokens
            if pat not in mapping.patterns or name not in chip.names:
                raise ValueError(f"unknown pattern or voice {pat} {name}")
            p, v, r = mapping.patterns.index(pat), chip.names.index(name), int(row)-1
            if not 0 <= r < chip.score.rows:
                raise ValueError("fx row outside pattern (starts at 1)")
            note = cell(chip.score, p, v, r)[0]
            if note in (0, 255):
                raise ValueError("fx requires a note on the same row")
            if op not in LIMITS or len(args) != len(LIMITS[op]):
                raise ValueError(f"unknown fx or wrong argument count: {op}")
            if op == "glide":
                if "?" in args[0]:
                    raise ValueError("expected glide target note")
                args[0] = _note(args[0], line)[0]
            if op == "wave":
                if chip.model not in (6581, 8580) or args[0] not in WAVES:
                    raise ValueError("wave needs a SID oscillator")
                args[0] = WAVES[args[0]]
            values = tuple(map(int, args))
            if any(not lo <= n <= hi for n,(lo,hi) in zip(values,LIMITS[op])):
                raise ValueError(f"{op} out of range {LIMITS[op]}")
            group = fx.setdefault((p, v, r), {})
            if op in group or op in ("drop","glide") and group.keys() & {"drop","glide"}:
                raise ValueError(f"duplicate/conflicting {op}")
            if op in ("drop","glide","vib","arp"):
                if chip.model == 203 and chip.patches[name][0] >= 3 or chip.model == 2612 and chip.routes[name] == "noise":
                    raise ValueError(f"cannot bend {name}")
            group[op] = values
        except ValueError as err:
            raise ValueError(f"line {line}: {err}") from err
    return fx


def steps(note, wave, vol, fx):
    """Relative substeps for one triggered cell. A new cell cancels the tail."""
    wave = fx.get("wave",(wave,))[0]
    vol = fx.get("vol",(vol,))[0]
    start = fx.get("delay",(0,))[0] * SUB
    yield start, (note, wave, vol)
    if not vol:
        return
    period, repeats = fx.get("retrig",(1,0))
    period *= SUB
    stop = fx.get("cut",(0,))[0] * SUB
    dest, ticks = fx.get("glide",(note,0))
    if "drop" in fx:
        distance, ticks = fx["drop"]
        dest = note - distance
    span = ticks * SUB
    hold = "arp" in fx or "vib" in fx
    arp = (0,*fx.get("arp",(0,0)))
    amount, cycle = fx.get("vib",(0,1))
    t = 1
    while hold or t <= max(stop,span,period*repeats):
        if t == stop:
            yield start+t, (255,0,0)
            return
        hit = t % period == 0 and t <= period*repeats
        if hit or t <= span or amount or ("arp" in fx and t % SUB == 0):
            u = min(t,span)/span if span else 1
            if "drop" in fx:
                u = 1-(1-u)**3
            pitch = note + (dest-note)*u + arp[t//SUB % 3]
            if amount:
                pitch += amount*.01*sin(tau*t/(cycle*SUB))
            pitch = min(127,max(1,pitch))
            yield start+t, (Retrigger(round(pitch)) if hit else Bend(pitch),wave,vol)
        t += 1


def expand(rows, fx, rate, bpm):
    pending = {}
    for frame, index, pattern, row, notes in rows:
        base = index * ROW
        attacks = []
        for v,n,w,vol in notes:
            pending.pop(v,None)
            group = fx.get((pattern,v,row))
            if not group:
                attacks.append((v,n,w,vol))
                continue
            seq = steps(n,w,vol,group)
            pending[v] = (base,seq,next(seq))
        changes = {}
        for v,(origin,seq,item) in tuple(pending.items()):
            while item and origin+item[0] < base+ROW:
                delta = origin+item[0]-base
                target = attacks if not delta else changes.setdefault(delta,[])
                target.append((v,*item[1]))
                item = next(seq,None)
            if item:
                pending[v] = origin,seq,item
            else:
                del pending[v]
        yield frame,index,attacks
        for delta in sorted(changes):
            yield ((base+delta)*15*rate + bpm*ROW-1)//(bpm*ROW), -1, changes[delta]
