// Velvet Circuit: dry, immediate arcade jazz-funk.  The short one-shots make
// a tracker groove read clearly on a small speaker, while the three sustained
// voices leave room for slides and chord stabs.
'use strict';

const S = require('../synth.cjs');
const { I } = require('../instruments.cjs');

const add = (parts) => {
  const out = new Float32Array(Math.max(...parts.map(x => x.length)));
  for (const x of parts) S.mix(out, x);
  return out;
};
const keys = () => S.chord([57, 60, 64, 67, 71], { wave: 'fm', ratio: 2, i: 1.9, i1: 0.2,
  a: 0.002, d: 0.58, s: 0.42, r: 0.13, len: 1.35, cut: 2600, famt: 1.1, fd: 0.22, q: 0.9, drive: 1.1 });
const mutedGuitar = () => {
  const ns = [57, 60, 64, 67], out = new Float32Array(S.len(0.58));
  for (let i = 0; i < ns.length; ++i) S.mix(out, S.string({ n: ns[i], len: 0.30, t60: 0.13,
    damp: 0.55, bright: 0.7, pick: 0.27, noise: 0.25, mute: 0.015, seed: 81 + i }), i * S.len(0.007), 0.48);
  return S.eq(S.drive(out, 1.25), [['hp', 160, 0.7], ['peak', 2100, 0.85, 4], ['lp', 6400, 0.7]]);
};
const shaker = () => {
  const n = S.len(0.18), out = new Float32Array(n), rnd = S.rng(347), bp = S.svf();
  for (let i = 0; i < n; ++i) {
    const t = i / S.SR, grains = Math.max(0, Math.sin(S.TAU * 38 * t)) ** 12;
    out[i] = bp(rnd() * 2 - 1, 5900, 1.8, 'bp') * grains * Math.exp(-t / 0.12);
  }
  return S.fadeOut(S.scale(out, 1.3));
};

module.exports = [
  { name: 'kick', root: 72, loop: false, make: () => I.kick({ f0: 215, f1: 60, d: 0.14, click: 0.73, clickF: 2600, drive: 1.9 }),
    meta: { family: 'drum', description: 'Round arcade kick with a compact beater.' } },
  { name: 'snare', root: 72, loop: false, make: () => add([I.snare({ f: 208, nd: 0.12, noise: 0.92, tone: 1.15 }), I.clap({ d: 0.045, v: 0.28 })]),
    meta: { family: 'drum', description: 'Tight snare with a small handclap edge.' } },
  { name: 'hat', root: 72, loop: false, make: () => I.hat({ d: 0.038, bright: 1.1, v: 0.82 }),
    meta: { family: 'drum', description: 'Dry closed hat for sixteenth-note grooves.' } },
  { name: 'bass', root: 33, loop: 'auto', make: () => S.eq(I.slap({ n: 33, d: 1.25 }), [['hp', 54, 0.7], ['peak', 780, 1.1, 2.5]]),
    meta: { family: 'bass', description: 'FM slap bass with a present finger attack.' } },
  { name: 'keys', root: 57, loop: 'auto', make: () => S.eq(keys(), [['peak', 385, 0.85, -3], ['hs', 1550, 0.7, 4]]),
    meta: { family: 'keys', description: 'Electric-piano A minor 9 chord.' } },
  { name: 'guitar', root: 57, loop: false, make: mutedGuitar,
    meta: { family: 'guitar', description: 'Muted A minor 7 guitar chop.' } },
  { name: 'lead', root: 69, loop: 'auto', make: () => S.tone({ n: 69, len: 1.45, wave: 'saw', uni: 2, spread: 6,
    cut: 1100, famt: 2.1, fa: 0.025, fd: 0.22, fs: 0.52, q: 1.0, a: 0.012, d: 0.4, s: 0.76, r: 0.08,
    vib: 9, vibRate: 5.3, vibDelay: 0.2, drive: 1.15 }),
    meta: { family: 'lead', description: 'Soft brass lead with a delayed vibrato.' } },
  { name: 'clap', root: 72, loop: false, make: () => I.clap({ d: 0.11, v: 0.92 }),
    meta: { family: 'drum', description: 'Wide handclap for backbeats and fills.' } },
  { name: 'shaker', root: 72, loop: false, make: shaker,
    meta: { family: 'drum', description: 'Seeded bead shaker with a fast granular tail.' } },
];
