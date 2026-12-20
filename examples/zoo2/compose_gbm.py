"""Scores and patch designs for the four GBM songs. Run from the project root
with python -S -m examples.zoo2.compose_gbm to regenerate the tracker projects.
A token like a~E5 is a glide at row A. +xyz appends a tracker command.
"""
import json
from math import exp, sin, tanh, tau
from pathlib import Path
from random import Random

from pmusic.gbm_core.encoder import encode_song, new_instrument


def pitch(key):
    if isinstance(key, int):
        return key
    return (int(key[-1]) - 1) * 12 + 'C D EF G A B'.index(key[0]) + key.count('#') - key.count('b')


def effect(code):
    return dict(cmd=code >> 8, val=code & 255)


def event(key, inst, *fx):
    cell = dict(note=pitch(key), inst=inst)
    if fx:
        cell['fx'] = list(map(effect, fx))
    return cell


def empty():
    return [{} for _ in range(16)]


def phrase(inst, text):
    out = empty()
    prev = None
    for token in text.split():
        row = int(token[0], 16)
        key, *extra = token[1:].split('+')
        assert not out[row], token
        fx = [int(code, 16) for code in extra]
        if key == '-':
            out[row] = dict(note=-1)
            prev = None
        elif not key:
            out[row] = dict(fx=list(map(effect, fx)))
        else:
            note = pitch(key.lstrip('~'))
            if key.startswith('~'):
                # The driver slides in period units. Scale speed for a 4-tick scoop.
                delta = abs(2 ** (-prev / 12) - 2 ** (-note / 12))
                fx.append(0x300 + max(1, min(255, round(1002 * delta))))
            prev = note
            out[row] = event(note, inst, *fx)
    return out


def hits(chart, kit):
    chart = chart.replace(' ', '')
    assert len(chart) == 16, chart
    return [kit.get(ch, {}) for ch in chart]


class Score:
    def __init__(self, name, groove, voices=4, **options):
        self.song = dict(format='gbm-song', version=1 if voices == 4 else 2, name=name,
                         rows=16, loop=0, grooves=[groove], instruments=[], tables=[],
                         waves=[], samples=[], orders=[], patterns=[], sfx=[], **options)
        self.voices = voices
        if voices > 4:
            self.song['voices'] = voices

    def patch(self, name, osc, volume, pace=0, macro=None, loop=None, **params):
        kind = osc if osc in ('wave', 'noise') else 'pulse'
        patch = new_instrument(kind, name)
        patch.update(volume=volume, envPace=pace, **params)
        if self.voices > 4:
            patch['osc'] = osc
        if macro:
            patch['table'] = len(self.song['tables'])
            rows = []
            for step in macro:
                row = dict(transpose=0, env=None, duty=None, pitch=0)
                row.update(step if isinstance(step, dict) else dict(transpose=step))
                rows.append(row)
            self.song['tables'].append(dict(name=name, rows=rows, loop=loop))
        self.song['instruments'].append(patch)
        return len(self.song['instruments']) - 1

    def wave(self, *harmonics):
        curve = [sum(a * sin(tau * i * k / 32) for k, a in enumerate(harmonics, 1))
                 for i in range(32)]
        peak = max(map(abs, curve))
        self.song['waves'].append([round(7.5 + v / peak * 7.5) for v in curve])
        return len(self.song['waves']) - 1

    def sample(self, name, duration, fn):
        curve = [fn(i / 8192) for i in range(round(duration * 8192))]
        peak = max(map(abs, curve))
        data = [round(7.5 + v / peak * 7.5) for v in curve]
        self.song['samples'].append(dict(name=name, data=data))
        return len(self.song['samples']) - 1

    def bar(self, *voices):
        assert len(voices) == self.voices
        pool = self.song['patterns']
        pat = []
        for cells in voices:
            p = dict(cells=cells)
            if p not in pool:
                pool.append(p)
            pat.append(pool.index(p))
        self.song['orders'].append(dict(pat=pat, tr=[0] * self.voices))

    def save(self, file, sfx, channel, speed, cells):
        song = self.song
        song['sfx'].append(dict(name=sfx, pattern=len(song['patterns']), channel=channel,
                                priority=4, speed=speed))
        song['patterns'].append(dict(name=sfx, cells=cells))
        assert len(song['orders']) == 16
        blob = encode_song(song, names=True)
        print(song['name'], len(blob), 'bytes')
        Path(__file__).with_name(file + '.gbm.json').write_text(
            json.dumps(song, separators=(',', ':')) + '\n', encoding='utf8')


def comet():
    s = Score('Comet Run', [6, 5])
    rocket = s.patch('Rocket', 'pulse', 10, 5, [dict(duty=0, pitch=-5), dict(duty=1),
                     0, dict(duty=2), 0, 0, dict(duty=1)], vibSpeed=6, vibDepth=2, vibDelay=9)
    thin = s.patch('Afterglow', 'pulse', 7, 3, duty=2, vibSpeed=4, vibDepth=3, vibDelay=11)
    power = s.patch('Power arp', 'pulse', 6, 2, duty=2, length=13)
    fifth = s.patch('Twin', 'pulse', 6, 4, duty=0, length=15)
    hard = s.wave(1, .42, .38, .18, .16, .12, .1)
    soft = s.wave(1, .20, .28, .03, .08)
    round_wave = s.wave(1, .06, .18)
    slam = s.patch('Kick bass', 'wave', 3, macro=[24, 10, 3, dict(duty=hard),
                   0, 0, dict(duty=soft), 0, 0, 0, 0, dict(duty=round_wave)], duty=round_wave)
    pick = s.patch('Pick', 'wave', 3, macro=[dict(pitch=14), 0, 0, dict(duty=soft)], duty=hard)
    kit = dict(
        K=event(28, s.patch('Turbo', 'noise', 15, 1, [3, -4, -11, -16, -21, -24], length=8)),
        S=event(31, s.patch('Flare', 'noise', 14, 1, [11, 2, -2, 0, 5, 6, 6, 6, 6], length=11)),
        h=event(43, s.patch('Steel', 'noise', 7, 1, length=4, duty=1)),
        o=event(40, s.patch('Open', 'noise', 8, 1, length=9)),
        g=event(34, s.patch('Stick', 'noise', 5, 1, length=5)),
        X=event(39, s.patch('Crash', 'noise', 12, 2, [4, 1, -1, 0])),
        t=event(27, s.patch('Tom', 'noise', 11, 1, [4, 1, -1, -4, -5], duty=1)))
    kit['r'] = event(33, kit['S']['inst'], 0x932)
    kit['!'] = event(31, kit['S']['inst'], 0x900)
    # D minor. A second falling fifth answers the first one step higher.
    tune = [
        '0D5 2- 3A4 5~C5 6D5 9F5 bE5 cD5 e- fA4',
        '0Bb4 3D5 5F5 6~G5 9F5 aD5 d- eC5 fBb4',
        '0C5 2- 3G4 5~Bb4 6C5 9E5 bD5 cC5 eG4',
        '0A4 2~C#5 6E5 8G5 aE5 bC#5 cA4 dC#5 eE5 fG5',
        '0A5 2- 3A4 5~C5 6D5 9F5 bG5 cA5 e- fA5',
        '0Bb5 3~A5 5F5 6D5 9Bb4 aD5 cF5 eG5',
        '0C6 3G5 5~A5 6G5 8E5 bG5 cC5 e-',
        '0C#5 3E5 5G5 6~A5 8- aG5 bE5 cC#5 eA4',
        '0G4 3~Bb4 8D5 bF5 eD5',
        '0A4 4~D5 8- aA4 cC5 eD5',
        '0Eb5 4~G5 8F5 aEb5 bD5 cBb4 eG4',
        '0A4 2C#5 4E5 6G5 8A5 a- eA4 fC5',
        '0D5 2- 3A4 5~C5 6D5 9F5 bE5 cD5 e- fA4',
        '0Bb4 3D5 5F5 6~G5 9F5 aD5 cBb5 eA5',
        '0G5 2~C6 5G5 6E5 8A5 bG5 cE5 dD5 eC5',
        '0C#5 3E5 5A5 6~D6 9- bA4 cC#5 dE5 eA5 fC#6']
    chords = 'D2 Bb1 C2 A1 D2 Bb1 C2 A1 G1 D2 Eb2 A1 D2 Bb1 C2 A1'.split()
    drums = [
        'K.hK S.h. K.Kh S.ho', 'K.hh S.Kh K.hK S.gK', 'K.hK S.ho K.K. S.hg', 'K.Kh S.K. K.hg Sr!t',
        'X.KK S.hK K.Kh S.ho', 'K.hh S.Kh K.hK S.gg', 'K.hK S.ho K.hh S.KK', 'K.Kh S.K. S... ttr!',
        'X... h..g S..h ..o.', 'K..g ..hK S... h.o.', 'K.h. g.o. S.K. h.gg', 'K.K. S.K. Sr!. .ttg',
        'X.hK S.hK K.Kh S.ho', 'K.hh S.Kh K.hK S.gK', 'K.hK S.ho K.KK S.hg', 'K.K. S.K. X..t Sr!K']
    for i, (mel, key, grid) in enumerate(zip(tune, chords, drums)):
        root = pitch(key)
        third = 3 if key in ('D2', 'G1') else 4
        grid = grid.replace(' ', '')
        bass, harmony = empty(), empty()
        bridge = 8 <= i < 12
        for r, hit in enumerate(grid):
            if hit in 'KX':
                bass[r] = event(root, slam)
        for r, step in ([(6, 7), (10, 12)] if bridge else [(2, 12), (6, 7), (10, 12), (14, 7)]):
            if not bass[r] and not (i in (7, 11, 15) and r >= 10):
                bass[r] = event(root + step, pick, 0xA08)
        if bridge:
            for r, step in zip([0, 3, 6, 8, 11, 14], [0, 7, 12, third + 12, 7, 12]):
                harmony[r] = event(root + 24 + step, fifth, 0)
        elif i >= 12:
            # Shadow the reprise in diatonic thirds.
            for r, cell in enumerate(phrase(rocket, mel)):
                n = cell.get('note', -1)
                if n >= 0:
                    harmony[r] = event(n - (4 if n % 12 in (1, 2, 4, 9) else 3), fifth, 0)
        else:
            for r in ([0, 3, 6, 10, 12, 14] if i < 4 else [0, 2, 5, 7, 8, 11, 14]):
                if i == 7 and r >= 8:
                    break
                harmony[r] = event(root + 24, power, 0x7C if r in (0, 10) else third * 16 + 7)
        s.bar(phrase(thin if bridge else rocket, mel), harmony, bass, hits(grid, kit))
    s.save('dmg', 'boost', 0, 2, phrase(rocket, '0D5 1A5 2D6 3A6 5+102')[:8])


def honey():
    s = Score('Honey Dip', [10, 6])
    reed = s.patch('Reed', 'pulse', 7, 6, [dict(duty=1, pitch=-9), dict(pitch=-3),
                   dict(duty=2)], vibSpeed=5, vibDepth=3, vibDelay=10)
    whistle = s.patch('Whistle', 'pulse', 7, 4, duty=1, vibSpeed=6, vibDepth=2, vibDelay=8)
    keys = s.patch('Comp', 'pulse', 5, 2, duty=1, length=11)
    bell = s.patch('Bell', 'pulse', 5, 3, [12, 0], duty=0)
    wood = s.wave(1, .51, .21, .02, .12, .06)
    body = s.wave(1, .29, .08)
    upright = s.patch('Upright', 'wave', 3, duty=wood, length=28,
                      macro=[dict(pitch=31), 0, 0, dict(duty=body)] + [0]*8 + [dict(env=2)])
    ghost = s.patch('Mute', 'wave', 2, duty=wood, length=6)
    rnd = Random(417)
    kick = s.sample('Felt', .086, lambda t: sin(tau*(61*t + 1.7*(1-exp(-74*t))))*exp(-32*t))
    tap = s.sample('Maple', .068, lambda t: (sin(tau*208*t) + .64*sin(tau*379*t)
                   + rnd.uniform(-.77, .77))*exp(-44*t))
    kit = dict(
        k=event(29, s.patch('Pedal', 'noise', 8, 1, [-1, -9, -13, -18], sample=kick)),
        s=event(32, s.patch('Brush', 'noise', 7, 2, [7, 4, 1, 0, 3, 4, 5, 6], sample=tap)),
        h=event(41, s.patch('Tick', 'noise', 5, 1, length=5)),
        o=event(42, s.patch('Sizzle', 'noise', 8, 2, [0, -4, -1, 0], duty=1)),
        g=event(35, s.patch('Drag', 'noise', 4, 1, length=5)),
        b=event(31, s.patch('Block', 'noise', 7, 1, [5, 1, 0], duty=1, length=5)))
    kit['r'] = event(34, kit['g']['inst'], 0x9A3, 0xA10)
    kit['!'] = event(32, kit['s']['inst'], 0x900)
    # Thirds and sevenths on the offbeats. Chromatic steps in the walking line.
    walk = [
        'G1 D2 F2 B1', 'C2 E2 G2 Ab2', 'G2 D2 Bb1 A1', 'G1 Bb1 B1 C2',
        'C2 E2 G2 F#2', 'F2 E2 D2 Ab1', 'G1 Bb1 D2 C#2', 'D2 A1 C2 D2',
        'Eb2 G2 Bb2 B2', 'C3 A2 F2 E2', 'D2 Bb1 G1 Ab1', 'A1 C2 D2 F#1',
        'G1 D2 F2 B1', 'C2 E2 G2 F#2', 'F2 E2 D2 C2', 'Bb1 A1 D2 F#1']
    shells = 'Bb3:7b E4:6a Bb3:7b F4:49 E4:6a D4:7b Bb3:7b F#3:6a G3:7b A3:6a F4:49 C4:69 Bb3:7b E4:6a A3:6a F#3:6a'.split()
    melody = [
        '0D5 2~F5 3G5 6- 7D5 9C5 aBb4 dG4 fBb4',
        '0C5 2~E5 5- 7G4 9A4 aC5 cE5 e-',
        '0D5 2~F5 3G5 6- 7D5 9F5 aG5 dF5 fD5',
        '0G5 3D5 5- 7C5 8~D5 c- fG4',
        '0A4 3C5 5~E5 7G5 9- bE5 dC5 fA4',
        '0G4 3~A4 5C5 7F5 aE5 cD5 eC5',
        '0Bb4 2~D5 3F5 6- 7G5 aD5 dBb4',
        '0A4 3C5 5F#4 7A4 8- dD4 fF4',
        '0G4 5~Bb4 8D5 e-',
        '0C5 3~Eb5 8A4 bC5 dF5',
        '0D5 4~F5 7G5 8Bb5 c- fG5',
        '0E5 2C5 4A4 6C5 8D5 a- cF#4 dA4 fC5',
        '0D5 2~F5 3G5 6- 7D5 9C5 aBb4 dG4 fBb4',
        '0C5 2~E5 5- 7G4 9A4 aC5 cE5 eG5',
        '0A5 3~G5 5F5 7Eb5 8C5 bA4 dG4 fA4',
        '0Bb4 2~A4 3G4 7- 9F#4 aA4 cC5 fC#5']
    beat = [
        'k.h. s..h k.h. s.go','k..g s.h. .bk. s..h','k.h. s.gh k.o. s..b','k..h s..b k.h. r.!.',
        'k.hb s..h .gk. s..o','k..h s.gh k..b s.gh','k.o. s..h .bk. s..g','k..b s..k .... r.!b',
        'o..g b..h k..h b..h','k..h b..g o..h b..g','k.o. b..h k..g s..b','k.b. s.hk b..g r.!o',
        'k.h. s..h k.hb s.go','k..g s.h. .bk. s..h','k.h. s.gh k.o. s..b','k..b s..h k.b. r.!g']
    for i, (m, chord, line, groove) in enumerate(zip(melody, shells, walk, beat)):
        root, arp = chord.split(':')
        comp, bass = empty(), empty()
        bridge = 8 <= i <= 11
        for j, n in enumerate(line.split()):
            bass[4*j] = event(n, upright)
            if (j + i) % 3 == 1:
                bass[4*j+3] = event(pitch(n)+12, ghost)
        if bridge:
            for j, step in zip([1, 3, 6, 10, 13, 15], [0, int(arp[0], 16), int(arp[1], 16), 12, 7, 0]):
                comp[j] = event(pitch(root) + step, bell, 0)
        else:
            for j in ([0, 3, 7, 10, 14], [2, 6, 9, 15], [0, 6, 11, 14], [3, 5, 10])[i % 4]:
                comp[j] = event(root, keys, int(arp, 16))
        s.bar(phrase(whistle if bridge else reed, m), comp, bass, hits(groove, kit))
    s.save('dmg2', 'tip', 1, 3, phrase(bell, '0G4 1Bb4 2D5 3A5 4~G5')[:9])


def glass():
    s = Score('Glass Tide', [8, 6], 8, filter=dict(cutoff=156, resonance=5, mode=1))
    crystal = s.wave(1, .05, .2, .14, .24, 0, .15)
    lead = s.patch('Glass', 'wave', 10, 3, [dict(pitch=4), 0, 0, dict(duty=1)], duty=crystal,
                   vibSpeed=5, vibDepth=1, vibDelay=10)
    s.wave(1, .17, .07, .14)
    echo = s.patch('Delay', 'triangle', 6, 2, [12, 0], length=14)
    left = s.patch('Velvet', 'pulse', 5, 3, width=71, pwm=3, filter=True, length=22)
    right = s.patch('Ivory', 'saw', 7, 3, filter=True, length=20)
    sub = s.patch('Sub', 'wave', 13, 5, [12, 3, 0], duty=s.wave(1, .17, .2))
    rnd = Random(18)
    thud = s.sample('Deep', .19, lambda t: tanh(1.78*sin(tau*(48*t + 2.3*(1-exp(-67*t))))
                    + rnd.uniform(-.92, .92)*exp(-670*t))*exp(-14*t))
    smack = s.sample('Hands', .16, lambda t: rnd.uniform(-1, 1)*(
        exp(-215*(t % .012)) if t < .036 else .74*exp(-26*(t-.036))) + .6*sin(tau*199*t)*exp(-30*t))
    kick = s.patch('Deep', 'sample', 15, sample=thud)
    clap = s.patch('Hands', 'sample', 15, sample=smack)
    kit = dict(K=event('C5', kick), k=event('E5', kick, 0x5B0), S=event('C5', clap),
               g=event('F5', clap, 0x570), r=event('A4', clap, 0x933),
               h=event(42, s.patch('Sand', 'noise', 6, 1, length=5)),
               x=event(39, s.patch('Pin', 'noise', 4, 1, length=4, duty=1)),
               O=event(40, s.patch('Wash', 'noise', 7, 2, [3, 1, -1, 0])),
               b=event(31, s.patch('Rim', 'noise', 6, 1, [6, 0, -1], duty=1, length=4)))
    kit['!'] = event('C5', clap, 0x900)
    # F#m9 / Dmaj9 / Amaj9 / C#7(b9). A split keyboard leaves the middle clear.
    melody = [
        '0C#5 3A4 5~B4 7C#5 aE5 dC#5', '2F#5 5E5 7C#5 9~A4 c- eE4',
        '0B4 3G#4 5~A4 7B4 aC#5 dE5', '2G#5 5F5 7C#5 9~G#4 c- eB4',
        '0C#5 3A4 5~B4 7C#5 aA5 dG#5', '0F#5 5E5 7C#5 9~A4 c- eF#4',
        '0A4 3D5 5~E5 7F#5 bA5 dF#5', '0F5 4~G#5 7B5 aG#5 d-',
        '0D5 6~F#5 bC#5', '0B4 4~D5 9F#4 dA4', '0G#4 5B4 7~C#5 bE5',
        '0D5 3C#5 5~B4 7G#4 9F4 b- eG#4', '0C#5 3A4 5~B4 7C#5 aE5 dC#5',
        '2F#5 5E5 7C#5 9~A4 cD5 eE5', '0F#5 3D5 5~E5 7F#5 aA5 dC#6',
        '0B5 3G#5 5~F5 7C#5 9- dG#4 eB4']
    voicings = dict(f='F#1 A3 E4', d='D2 F#3 C#4', a='A1 C#4 G#4',
                    c='C#2 F3 B3', b='B1 D4 A4', e='E2 G#3 D4')
    drums = [
        'K.hx S..K x.O. S.kh','K.h. S.bx .KOg S.xh','K.hb S..K h.xk S.O.',
        'K.hx S.kb .KO. r.!x','K.Ox S.bK x.h. S.kh','K.h. S.bg .KOx S.Kx',
        'K.hb S..K h.xk S.Og','K.xK S.bx K... r.!b','K..x ..O. S..g ..h.',
        'K.h. ..bK S... h.xg','K.O. ..x. S.kx ..hb','K..b S.gK .hb. r.!x',
        'K.hx S..K x.O. S.kh','K.hb S.gx .KOg S.Kh','K.hb S..K h.xk S.Og','K.hK S..x K.bk r.!g']
    trail = [{}]*3
    for i, (symbol, text, grid) in enumerate(zip('fdac fdbc d b e c fdbc'.replace(' ', ''), melody, drums)):
        lo, mid, high = map(pitch, voicings[symbol].split())
        m = phrase(lead, text)
        l, r, bass = empty(), empty(), empty()
        for cell in m:
            trail.append(event(cell['note'], echo, 0x801 if i % 2 else 0x802)
                         if cell.get('note', -1) >= 0 else {})
        bridge = 8 <= i <= 11
        for j in ([0, 7, 12] if bridge else [2, 5, 10, 15] if i % 2 else [0, 6, 11]):
            l[j] = event(mid, left, 0x802, 0x1000 + (118 if bridge else 168), 0x12FE)
            r[j] = event(high + (7 if j == 15 and symbol == 'd' else 0), right, 0x801, 0x702)
        for j, step in ([(0, 0), (10, 7)] if bridge else [(0, 0), (5, 12), (7, 0), (11, 7), (14, 0)]):
            bass[j] = event(lo+step, sub)
        if not bridge:
            bass[12] = event(lo, sub, 0x340)
        s.bar(m, trail[:16], l, r, bass, *(hits(grid, {k: kit[k] for k in chars})
                                          for chars in ('Kk', 'Sgr!', 'hxOb')))
        trail = trail[16:]
    s.save('playdate', 'ripple', 1, 3, phrase(lead, '0F#5 1A5 2C#6 4A5 5C#6 6E6')[:12])


def chrome():
    s = Score('Chrome Cat', [6, 4, 5, 5], 8, filter=dict(cutoff=139, resonance=7, mode=1))
    lead = s.patch('Razor', 'pulse', 7, 4, [dict(duty=22, pitch=-6), dict(duty=61), 0, 0,
                   dict(duty=108)], pwm=-2, vibSpeed=7, vibDepth=2, vibDelay=8)
    answer = s.patch('Answer', 'triangle', 9, 2, [7, 0], length=12)
    strings = s.patch('Strings', 'saw', 5, 7, vibSpeed=4, vibDepth=2, vibDelay=12)
    acid = s.patch('Acid', 'saw', 10, macro=[dict(transpose=12, fx=effect(0x109A)),
                   dict(transpose=3, fx=effect(0x12FA)), 0, 0, 0, 0, 0, 0, dict(fx=effect(0x1200))],
                   filter=True)
    rnd = Random(523)
    boom = s.sample('Punch', .138, lambda t: tanh(2.4*sin(tau*(56*t+3*(1-exp(-65*t)))) +
                    rnd.uniform(-1.8, 1.8)*exp(-340*t))*exp(-18*t))
    snap = s.sample('Wire', .155, lambda t: tanh(1.8*sin(tau*(178*t+.85*(1-exp(-91*t))))*exp(-28*t)
                    + 1.4*rnd.uniform(-1, 1)*exp(-17*t)))
    kick = s.patch('Punch', 'sample', 15, sample=boom)
    snare = s.patch('Wire', 'sample', 15, sample=snap)
    tom = s.patch('Rototom', 'triangle', 13, 1, [dict(osc='noise'), dict(osc='triangle',
                  transpose=16), 9, 4, 1, 0, -2, -4], length=10)
    kit = dict(K=event('C5', kick), k=event('G5', kick, 0x5B0),
               S=event('C5', snare), g=event('G5', snare, 0x560),
               r=event('D5', snare, 0x933), **{'!':event('A4', snare, 0x900)},
               t=event('F3', tom), T=event('A3', tom),
               b=event(33, s.patch('Chop', 'noise', 7, 1, [5, -3, 0], duty=1, length=5)),
               h=event(41, s.patch('Ride', 'noise', 6, 1, length=5)),
               x=event(43, s.patch('Tip', 'noise', 5, 1, length=4, duty=1)),
               O=event(38, s.patch('Splash', 'noise', 9, 2, [6, 2, 0, 1])))
    # E Phrygian riff over a chromatic turnaround. Four bars of half-time
    # move the lead to the triangle and answer in the register above it.
    tune = [
        '0E4 1~B4 4- 6E5 7F5 8~E5 bB4 eG4', '0F4 1~C5 4- 6F5 7G5 8~F5 bC5 eA4',
        '0E4 1~B4 4- 6E5 7F5 8~E5 bG5 eF5', '0D#5 3B4 5~A4 7F#4 aB4 c- fD#5',
        '0E5 1~B5 4- 6E5 7F5 8~E5 bB4 eG4', '0F4 1~C5 4- 6F5 7G5 8~A5 bG5 eF5',
        '0G5 3~E5 5C5 7G4 9- bC5 dE5 fG5', '0F#5 3D#5 5B4 7~F#4 9- eF#4 fG4',
        '0A4 6C5 aE5 eG5', '0F5 6C5 aA4 eF4', '0G4 6B4 aD5 eG5',
        '0F#5 3D#5 6B4 9A4 cF#4 eD#4', '0E4 1~B4 4- 6E5 7F5 8~E5 bB4 eG4',
        '0F4 1~C5 4- 6F5 7G5 8~F5 bC5 eA4', '0G5 1~C6 4- 6G5 7A5 8~G5 bE5 dC5 fG4',
        '0B4 2~D#5 5F#5 7A5 9B5 b- eB4 fD#5']
    breaks = [
        'K..g S..b .gK. S.kt','K.bk S..g K.S. .gSk','K..b S.gK ..K. S.gb','K.kg S.bK .Sg. r!Tt',
        'K.Tg S..b .gK. S.kt','K.bk S..g K.gS .gSk','K.Tb S.gK ..Kb S.gT','K.K. S.bK S... Ttr!',
        'K... ..g. S..b ..t.', 'K..g ..k. S... .Ttb','K..b .kg. S..t ..gb','K.Tt S..K S.r! Ttbg',
        'K.bK S..g .gK. S.kt','K.bk S.Tg K.S. .gSk','K.Tb S.gK ..Kb S.gT','K.Kg S.bK .Sg. r!Tt']
    cymbals = ['O.hx h.xh h.hx h.x.', 'h.xx h.h. O.xx h.h.', 'h.hx h.hx h.h. O.hx', 'h.hh x.h. h.xh ....']
    for i, (m, br, key) in enumerate(zip(tune, breaks, 'E2 F2 E2 B2 E2 F2 C2 B2 A2 F2 G2 B2 E2 F2 C2 B2'.split())):
        n = pitch(key)
        third = 3 if key in ('E2', 'A2') else 4
        bridge = 8 <= i <= 11
        bass, pad, echo = empty(), empty(), empty()
        for j, step in ([(0, 0), (6, 12), (11, 7)] if bridge else
                        [(0, 0), (3, 12), (6, 0), (7, 7), (10, 0), (13, 12), (15, 7)]):
            bass[j] = event(n+step, acid)
        if not bridge:
            bass[4] = event(n, acid, 0x39E)
            bass[8] = event(n, acid, 0x36B)
        if i in (7, 15):
            bass[9:] = [dict(note=-1)] + [{}]*6
        pad[0] = event(n+12+third, strings, 0, 0x802)
        pad[8] = event(n+19, strings, 0x801, 0x30E)
        for j, step in zip([2, 4, 5, 10, 12, 13], [7, 12, 12+third, 19, 12+third, 12]):
            echo[j] = event(n+24+step, answer, 0x801 if j < 8 else 0x802)
        riff = phrase(lead, m)
        if bridge:
            riff = phrase(lead, '2- b-')
            riff[3] = event(n+31, lead, 0x553)
            echo = phrase(answer, m)
        ride = 'O... h.x. h... h.x.' if bridge else cymbals[i%4]
        s.bar(riff, echo, pad, bass, hits(br, {k: kit[k] for k in 'Kk'}),
              hits(br, {k: kit[k] for k in 'Sgr!'}), hits(br, {k: kit[k] for k in 'tTb'}), hits(ride, kit))
    s.save('playdate2', 'pounce', 0, 2, phrase(lead, '0B3 1~B5 4E6 5+20A')[:11])


if __name__ == '__main__':
    comet()
    honey()
    glass()
    chrome()
