// Prism Breaks: damp concrete, wet neon and a bright melody above a clipped
// breakbeat.  This is intentionally a tracker-sized kit: nine samples cover
// a whole late-90s jungle cue without borrowing the Overturn instruments.
'use strict';

const S = require('../synth.cjs');

const add = (a, b, gain = 1) => S.mix(a, b, 0, gain);
const drum = (x, gain = 1) => S.scale(x, gain);

function kick() {
  const x = S.kick({ f0: 205, f1: 54, pt: 0.024, d: 0.15, click: 0.72,
    drive: 2.3, len: 0.42, seed: 91 });
  // A compact midrange knock keeps the kick audible under a reese on speakers.
  add(x, S.tone({ f: 132, len: 0.018, wave: 'sine', a: 0.001, d: 0.018, s: 0, r: 0.004 }), 0.18);
  return S.eq(S.drive(x, 1.35), [['peak', 960, 0.8, 3]]);
}

function snare() {
  const x = S.snare({ f: 198, nd: 0.135, noise: 1.28, tone: 0.82, seed: 309 });
  add(x, S.filter(S.sweep({ f0: 1800, f1: 6700, len: 0.055, shape: 'down', q: 1.6, seed: 310 }), 'hp', 1100), 0.43);
  return drum(S.drive(x, 1.5), 1.12);
}

function hat() {
  const x = S.hat({ d: 0.027, noise: 0.95, tune: 1.28, cut: 6100, seed: 311 });
  return drum(S.filter(x, 'hp', 4200), 0.82);
}

function reese() {
  const x = S.tone({ n: 33, len: 1.3, wave: 'saw', uni: 3, spread: 23,
    sub: 0.48, cut: 430, famt: 2.1, fa: 0.006, fd: 0.23, fs: 0.32, q: 1.15,
    a: 0.003, d: 0.42, s: 0.78, r: 0.09, drive: 1.8, seed: 312 });
  // An octave FM rasp reads on the Playdate's small speaker.
  add(x, S.tone({ n: 45, len: 0.45, wave: 'fm', ratio: 1.98, i: 1.7, i1: 0.2,
    a: 0.002, d: 0.13, s: 0, r: 0.04, seed: 313 }), 0.22);
  return S.eq(S.drive(S.filter(x, 'lp', 2400), 1.55), [['ls', 93, 0.7, -3], ['peak', 720, 0.9, 3]]);
}

function stab() {
  const x = S.chord([57, 60, 64, 67], { wave: 'fm', ratio: 2.4, i: 2.4, i1: 0.22,
    a: 0.002, d: 0.15, s: 0.08, r: 0.055, len: 0.32, seed: 314 });
  add(x, S.chord([69, 72, 76, 79], { wave: 'sine', a: 0.001, d: 0.04, s: 0, r: 0.025,
    len: 0.18, seed: 315 }), 0.35);
  return S.drive(S.filter(x, 'hp', 160), 1.3);
}

function pad() {
  const x = S.chord([57, 60, 64, 67], { wave: 'organ', uni: 2, spread: 11,
    a: 0.28, d: 0.85, s: 0.76, r: 0.65, len: 1.7, cut: 1850, q: 0.72,
    vib: 7, vibRate: 0.28, vibDelay: 0.05, seed: 316 });
  add(x, S.reverb(x, { room: 0.74, damp: 0.62, hp: 420 }), 0.7);
  return S.filter(x, 'lp', 3600);
}

function lead() {
  const x = S.tone({ n: 69, len: 0.8, wave: 'fm', ratio: 2.01, i: 4.4, i1: 0.32,
    a: 0.004, d: 0.24, s: 0.48, r: 0.12, vib: 17, vibRate: 5.8, vibDelay: 0.08,
    cut: 4100, famt: 0.75, fd: 0.08, q: 1.1, seed: 317 });
  add(x, S.echo(x, { time: 0.094, fb: 0.28, lp: 3000 }), 0.42);
  return S.drive(x, 1.18);
}

function ghost() {
  const x = S.snare({ f: 240, nd: 0.07, noise: 1.15, tone: 0.28, seed: 318 });
  return drum(S.filter(x, 'hp', 700), 0.5);
}

function ride() {
  const x = S.openHat({ d: 0.24, len: 0.65, noise: 0.5, tune: 0.72,
    cut: 5300, dark: 7200, seed: 319 });
  add(x, S.tone({ f: 2850, len: 0.035, wave: 'sine', a: 0.001, d: 0.04, s: 0, r: 0.01 }), 0.18);
  return drum(S.filter(x, 'hp', 2400), 0.78);
}

module.exports = [
  { name: 'kick', meta: { family: 'drum', description: 'Reinforced kick' }, root: 72, loop: false, make: kick },
  { name: 'snare', meta: { family: 'drum', description: 'Break snare' }, root: 72, loop: false, make: snare },
  { name: 'hat', meta: { family: 'drum', description: 'Closed hat' }, root: 72, loop: false, make: hat },
  { name: 'bass', meta: { family: 'bass', description: 'Detuned Reese' }, root: 33, loop: 'auto', make: reese },
  { name: 'stab', meta: { family: 'synth', description: 'FM minor seven' }, root: 57, loop: false, make: stab },
  { name: 'pad', meta: { family: 'synth', description: 'Organ minor seven' }, root: 57, loop: 'auto', make: pad },
  { name: 'lead', meta: { family: 'synth', description: 'Echo mallet' }, root: 69, loop: 'auto', make: lead },
  { name: 'ghost', meta: { family: 'drum', description: 'Ghost snare' }, root: 72, loop: false, make: ghost },
  { name: 'ride', meta: { family: 'drum', description: 'Ride bell' }, root: 72, loop: false, make: ride },
];
