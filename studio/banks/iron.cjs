// Iron Arcade: nine tracker-ready voices for tight industrial metal.
// Roots follow the Studio convention. The guitars deliberately leave room
// below 120 Hz for the kick and bass on small speakers.
'use strict';

const S = require('../synth.cjs');
const { I, G } = require('../instruments.cjs');

const AMP = {
  tight: { gain: 31, tight: 165, mid: [1150, 7], fizz: 6200,
    cab: { hp: 120, pres: [2100, 4, 0.8], lp: 5700 }, post: [['hp', 145, 0.7], ['peak', 260, 0.8, -3]] },
  lead: { gain: 34, tight: 180, mid: [1450, 8], fizz: 6800,
    cab: { hp: 160, pres: [2600, 5, 0.8], lp: 6000 }, post: [['hp', 170, 0.7]] },
};

const amp = (x, a) => S.eq(S.amp(x, AMP[a]), AMP[a].post);
const layer = (a, b, gain = 1) => { S.mix(a, b, 0, gain); return a; };
const tone = o => S.tone(o);

module.exports = [
  { name: 'kick', meta: { family: 'drum', description: 'Steel kick' }, root: 72, loop: false, make: () =>
    layer(I.kick({ f0: 310, f1: 55, pt: 0.022, d: 0.13, click: 0.95, clickF: 3700, drive: 3.2 }),
      tone({ f: 64, len: 0.1, wave: 'sine', a: 0.001, d: 0.08, s: 0, r: 0.01 }), 0.26) },
  { name: 'snare', meta: { family: 'drum', description: 'Clap snare' }, root: 72, loop: false, make: () =>
    layer(I.snare({ f: 205, td: 0.045, nd: 0.115, noise: 1.5, tone: 0.8, hp: 1150, lp: 9500, drive: 2.8 }),
      I.clap({ d: 0.055, f: 1450 }), 0.34) },
  { name: 'hat', meta: { family: 'drum', description: 'Closed hat' }, root: 72, loop: false, make: () =>
    S.eq(I.hat({ d: 0.031, noise: 0.8, cut: 6100, tune: 1.16 }), [['hp', 5200, 0.7]]) },
  { name: 'bass', meta: { family: 'bass', description: 'Driven sub bass' }, root: 33, loop: 'auto', make: () => {
    const x = tone({ n: 33, len: 1.1, wave: 'saw', uni: 2, spread: 5, sub: 0.48, cut: 205, famt: 3.8, fd: 0.045, fs: 0.14,
      q: 1.8, a: 0.001, d: 0.17, s: 0.7, r: 0.04, drive: 3.1 });
    return S.eq(layer(x, tone({ n: 45, len: 0.42, wave: 'square', pw: 0.28, a: 0.001, d: 0.14, s: 0, r: 0.01 }), 0.22), [['hp', 46, 0.7], ['peak', 740, 0.85, 3]]);
  } },
  { name: 'chug', meta: { family: 'guitar', description: 'Palm mute' }, root: 45, loop: false, make: () =>
    amp(S.scale(G.chug({ n: 45, d: 0.16 }), 1.22), 'tight') },
  { name: 'power', meta: { family: 'guitar', description: 'Sustained fifth' }, root: 45, loop: 'auto', make: () =>
    amp(S.eq(G.chord({ n: 45, d: 1.7 }), [['lp', 5400, 0.7]]), 'tight') },
  { name: 'lead', meta: { family: 'guitar', description: 'Octave guitar solo' }, root: 69, loop: 'auto', make: () =>
    amp(layer(G.note({ n: 69, d: 1.45, mark: '~' }),
      tone({ n: 81, len: 0.7, wave: 'square', pw: 0.31, cut: 2300, famt: 1.5, fd: 0.16, fs: 0.3, q: 1.5,
        a: 0.004, d: 0.22, s: 0.5, r: 0.04, vib: 18, vibDelay: 0.15, drive: 1.8 }), 0.19), 'lead') },
  { name: 'tom', meta: { family: 'drum', description: 'Floor tom' }, root: 72, loop: false, make: () =>
    layer(I.tom({ f: 104, d: 0.29, len: 0.55, v: 1.18 }), I.kick({ f0: 155, f1: 92, pt: 0.045, d: 0.12, click: 0.08, len: 0.4 }), 0.24) },
  { name: 'crash', meta: { family: 'drum', description: 'Crash cymbal' }, root: 72, loop: false, make: () =>
    S.eq(I.crash({ d: 0.72, len: 2.5, noise: 0.92, tune: 1.12, cut: 3900, dark: 5800 }), [['hp', 2600, 0.7]]) },
];
