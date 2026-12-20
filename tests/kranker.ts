// Optional native PDX integration against Kranker's local Rev. B profile.
import { readFileSync, readdirSync } from "node:fs";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

const [emulator, pdx, mode] = process.argv.slice(2);
const profile = mode === "--profile";
const seconds = profile ? 13 : 5;
const measurements: string[] = [];
if (!pdx) throw Error("usage: bun tests/kranker.ts <playdate-emu> <native.pdx>");
const web = resolve(emulator, "web");
const moduleAt = (id: string) => import(pathToFileURL(join(web, "src", id + ".ts")).href);
const { PDJit } = await moduleAt("jit");
const { uploadAsset } = await moduleAt("asset-upload");
const { SYSTEM_FONTS } = await moduleAt("system-fonts");
const wasm = await WebAssembly.compile(readFileSync(join(web, "pdweb.wasm")));
const runtime = await WebAssembly.instantiate(wasm, PDJit.envImports());
const e = runtime.exports as any;
PDJit.install(e);
PDJit.enable(true);
if (e.emu_new() !== 1) throw Error("Kranker initialization failed");
for (const name of readdirSync(pdx, {recursive: true, encoding:"utf8"})) {
  const file = Bun.file(join(pdx, name));
  if (await file.exists()) uploadAsset(e, name.replaceAll("\\", "/"), readFileSync(join(pdx, name)));
}
for (const name of SYSTEM_FONTS)
  uploadAsset(e, "/System/Fonts/" + name, readFileSync(join(web, "fonts", name)));
const binary = readFileSync(join(pdx, "pdex.bin"));
e.scratch_reset();
const p = e.scratch_alloc(binary.length);
new Uint8Array(e.memory.buffer, p, binary.length).set(binary);
if (e.emu_load_elf(p, binary.length) !== 0) throw Error("pdex.bin rejected");
PDJit.enable(true);
e.emu_audio_configure(1);
if (e.emu_timing_configure(1) !== 1) throw Error("Rev. B mode unavailable");
const samples: Buffer[] = [];
let remainder = 0, peak = 0, frames = 0, charges = 0, portions = 0;
function step(fn: (budget:number) => number) {
  let result;
  do {
    if (++portions > 100000) throw Error("emulator stalled");
    result = fn(200000);
    const text = new TextDecoder().decode(new Uint8Array(e.memory.buffer, e.emu_console_ptr(), e.emu_console_len()));
    if (text) console.error(text);
    if (profile) measurements.push(...text.match(/PMBENCH1[^\r\n]*/g) ?? []);
    e.emu_console_clear();
  } while (result === 2);
  if (result !== 1) throw Error("Kranker returned " + result);
}
for (let i = 0; i < 50 * seconds && frames < 44100 * seconds; i++) {
  step(e.emu_frame);
  const ms = Math.max(1000 / (e.emu_refresh_rate() || 30), e.emu_frame_work_ms(), e.emu_frame_display_ms());
  remainder += ms;
  if (e.emu_timing_interval(ms) !== 1 || e.emu_advance_time(Math.floor(remainder)) !== 1)
    throw Error("guest clock refused interval");
  remainder %= 1;
  const before = e.emu_debug_cycles();
  step(e.emu_audio_render);
  charges += Number(e.emu_debug_cycles() - before);
  for (let block = 0; block < 8; block++) {
    const n = e.emu_audio_take(2048);
    if (!n) break;
    const pcm = new Float32Array(e.memory.buffer, e.emu_audio_ptr(), 2*n);
    for (const v of pcm) peak = Math.max(peak, Math.abs(v));
    samples.push(Buffer.from(new Uint8Array(pcm.buffer, pcm.byteOffset, pcm.byteLength)));
    frames += n;
  }
  await new Promise(done => setTimeout(done, 0));
}
if (frames < 44100 || !(peak > 0 && peak <= 1)) throw Error("invalid audio: " + frames + " frames, peak " + peak);
if (profile) {
  if (measurements.length !== 3) throw Error("expected three complete PMBENCH1 reports");
  for (const [i, line] of measurements.entries()) {
    const m = Object.fromEntries([...line.matchAll(/(\w+)=(\d+)/g)].map(a => [a[1], Number(a[2])]));
    if (m.fx !== i || !(m.calls > 0 && m.frames >= 176400) || m.fired !== (i ? 8 : 0) || m.refused !== 0)
      throw Error("invalid benchmark phase " + line);
  }
}
await Bun.write(profile ? "build/profile.f32le" : "build/kranker.f32le", Buffer.concat(samples));
console.log(JSON.stringify({mode:"Rev. B", frames, peak, updates:e.emu_completed_updates(), audioArmCharges:charges}));
