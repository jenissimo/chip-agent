#!/usr/bin/env node
// Named, compact starting points for the Studio sampler.  The parameters in
// `make` deliberately stay ordinary Studio calls, so a composer can fork one
// and change a value instead of reverse engineering an opaque sample.
'use strict';

const path = require('path');
const S = require('./synth.cjs');
const { I, G } = require('./instruments.cjs');
const { AMPS } = require('./master.cjs');
const { exportBank } = require('./samples.cjs');

const amp = (x, name) => S.eq(S.amp(x, AMPS[name]), AMPS[name].post || []);
const preset = (name, family, root, loop, make, description) =>
  ({ name, family, root, loop, make, description, meta: { family, description } });

const PRESETS = [
  preset('guitar_rhythm', 'guitar', 45, false,
    () => amp(G.chord({ n: 45, d: 1.6 }), 'gtr'),
    'Open power chord, cabinet coloured for rhythm parts.'),
  preset('guitar_sustain', 'guitar', 45, 'auto',
    () => amp(G.chord({ n: 45, d: 1.8 }), 'gtr'),
    'Sustaining power chord with an automatically crossfaded loop.'),
  preset('guitar_chug', 'guitar', 45, false,
    () => amp(G.chug({ n: 45, d: 0.20 }), 'gtr'),
    'Palm-muted chug for tracker rows.'),
  preset('guitar_lead', 'guitar', 69, 'auto',
    () => amp(G.note({ n: 69, d: 1.4, mark: '~' }), 'lead'),
    'Wide-vibrato lead guitar.'),
  preset('bass_driven', 'bass', 33, 'auto',
    () => S.eq(G.bass({ n: 33, d: 0.9 }), [['hp', 38, 0.7]]),
    'Driven saw bass with small-speaker harmonics.'),
  preset('bass_slap', 'bass', 33, 'auto',
    () => I.slap({ n: 33, d: 0.85 }),
    'FM and saw bass with a percussive front.'),
  preset('kick_punch', 'drum', 72, false,
    () => I.kick({ f0: 260, f1: 50, d: 0.16, click: 0.72 }),
    'Short click, fast pitch fall, tuned for a tracker downbeat.'),
  preset('snare_crack', 'drum', 72, false,
    () => I.snare({ f: 195, nd: 0.16, noise: 1.28, tone: 0.90 }),
    'Bright noise transient and tonal body.'),
  preset('hat_bright', 'drum', 72, false,
    () => I.hat({ d: 0.045, bright: 1.15 }),
    'Closed hat with enough upper harmonics after downsampling.'),
  preset('tom_floor', 'drum', 72, false,
    () => I.tom({ f: 112, d: 0.34 }),
    'Low tom for fills.'),
  preset('acid_stab', 'synth', 45, false,
    () => G.acid({ n: 45, d: 0.25, acc: 0.82 }),
    'Resonant accented saw.'),
  preset('pad_wide', 'synth', 57, 'auto',
    () => G.pad({ ns: [57, 60, 64], d: 1.8 }),
    'Detuned three-note pad.'),
];

function choose(text) {
  if (!text) return PRESETS;
  const names = new Set(text.split(',').map(x => x.trim()).filter(Boolean));
  const bank = PRESETS.filter(p => names.has(p.name));
  if (bank.length !== names.size) {
    const absent = [...names].filter(name => !bank.some(p => p.name === name));
    throw Error('unknown preset: ' + absent.join(', '));
  }
  return bank;
}

function list() {
  for (const p of PRESETS) console.log(p.name.padEnd(16) + p.family.padEnd(8) + p.description);
}

if (require.main === module) {
  const argv = process.argv.slice(2);
  const opt = key => { const i = argv.indexOf(key); return i < 0 ? null : argv[i + 1]; };
  if (argv.includes('--list')) { list(); process.exit(0); }
  const out = opt('--out');
  if (!out) {
    console.error('usage: node presets.cjs --out outdir [--rate 22050] [--only guitar_chug,kick_punch] | --list');
    process.exit(2);
  }
  const meta = exportBank(choose(opt('--only')), path.resolve(out), { rate: Number(opt('--rate') || 0) });
  console.log('Wrote ' + meta.length + ' WAV files and bank.json to ' + path.resolve(out));
}

module.exports = { PRESETS, choose };
