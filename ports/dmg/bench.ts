// Optional hardware-budget check using an already built Game Boy Lab music-box.
// bun ports/dmg/bench.ts <gameboy-lab> <song.gbm> [--sfx]
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

const [root, file, withSfx] = process.argv.slice(2);
if (!root || !file) throw Error("expected gameboy-lab directory and GBM1 song");
const { createEmulator } = await import(pathToFileURL(resolve(root, "shared/lib/emulator.ts")).href);
const base = resolve(root, "experiments/music-box");
const blob = new Uint8Array(await Bun.file(file).arrayBuffer());
if (blob.length > 8192 || blob.length < 24 || blob[0] !== 71 || blob[1] !== 66 || blob[2] !== 1)
  throw Error("music-box cart RAM accepts GBM1 up to 8192 bytes");
if (withSfx && !blob[6]) throw Error("song has no effects");
const gb = await createEmulator({
  rom: resolve(base, "dist/music-box.gb"), symbols: resolve(base, "build/music-box.noi")
});
try {
  gb.step(30);
  blob.forEach((value, i) => gb.poke(0xa000 + i, value));
  const ack = gb.read("host_ack");
  gb.write("host_order", 0);
  gb.write("host_row", 0);
  gb.write("host_cmd", 1);
  gb.step(3);
  if (ack === gb.read("host_ack") || !gb.read("gbm_playing")) throw Error("ROM rejected playback");
  gb.write("bench_on", 1);
  gb.step(2);
  const costs: number[] = [];
  let frame = gb.read("frames"), row = gb.read("gbm_row"), advances = 0;
  for (let i = 0; i < 1200; ++i) {
    if (withSfx && i % 40 === 0) {
      gb.write("host_arg", (i / 40) % blob[6]);
      gb.write("host_cmd", 8);
    }
    gb.step(1);
    const next = gb.read("frames");
    if (next === frame) continue;
    frame = next;
    costs.push(gb.read("bench_div") * 64 + 32);
    if (gb.read("gbm_row") !== row) ++advances;
    row = gb.read("gbm_row");
  }
  if (!costs.length || (!advances && blob[3] > 1)) throw Error("sequencer stalled");
  costs.sort((a, b) => a - b);
  console.log(JSON.stringify({
    bytes: blob.length, frames: costs.length, advances, sfx: !!withSfx,
    mean: Math.round(costs.reduce((a, b) => a + b) / costs.length),
    p99: costs[Math.floor(costs.length * .99)], max: costs.at(-1),
    frameBudget: 17556, unit: "M-cycles", resolution: 64
  }));
} finally {
  gb.close();
}
