import { readFileSync } from "node:fs";

const [wasmPath, scorePath, rateText, seedText, eventsText, framesText, blockText] = process.argv.slice(2);
const { instance } = await WebAssembly.instantiate(readFileSync(wasmPath));
const x = instance.exports;
const memory = new Uint8Array(x.memory.buffer);
const score = readFileSync(scorePath);
if (score.length > x.pmw_blob_capacity()) throw new Error("score exceeds WASM capacity");
memory.set(score, x.pmw_blob_ptr());
const rate = Number(rateText), seed = Number(seedText), block = Number(blockText);
if (!x.pmw_load(score.length, rate, seed)) throw new Error("invalid PM01");
const events = JSON.parse(eventsText);
const frames = Number(framesText);
if (!Number.isInteger(frames) || frames < 0 || !Number.isInteger(block) || block < 1 || block > x.pmw_frame_capacity())
  throw new Error("invalid render range");
let at = 0;
for (const event of events) {
  const until = event[0];
  if (!Number.isInteger(until) || until < at || until >= frames) throw new Error("event outside render range");
  while (at < until) {
    const n = Math.min(block, until - at);
    if (!x.pmw_render(n)) throw new Error("render capacity");
    process.stdout.write(Buffer.from(memory.buffer, x.pmw_pcm_ptr(), n * 4));
    at += n;
  }
  const name = Buffer.from(event[1], "ascii");
  memory.set(name, x.pmw_name_ptr());
  if (!x.pmw_sfx(name.length)) throw new Error("effect was rejected");
}
while (at < frames) {
  const n = Math.min(block, frames - at);
  if (!x.pmw_render(n)) throw new Error("render capacity");
  process.stdout.write(Buffer.from(memory.buffer, x.pmw_pcm_ptr(), n * 4));
  at += n;
}
