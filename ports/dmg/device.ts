// Build the hardware cartridge, then independently check its histogram in binjgb.
import { resolve, join } from "node:path";
import { pathToFileURL } from "node:url";
import { mkdirSync, copyFileSync, writeFileSync } from "node:fs";

const lab = resolve(process.argv[2] || "../gameboy-lab");
const moduleAt = (id: string) => import(pathToFileURL(join(lab, "shared/lib", id + ".ts")).href);
const { buildRom, headerChecksum } = await moduleAt("rom");
const { createEmulator } = await moduleAt("emulator");
const build = "build/dmg";
mkdirSync(build, { recursive: true });
const result = Bun.spawnSync(["python", "-m", "pmusic", "build", "examples/portable.pm",
  build + "/portable.gbm", "--target", "dmg", "--allow-lossy"], {stderr:"inherit"});
if (result.exitCode) throw Error("GBM export failed");
const data = new Uint8Array(await Bun.file(build + "/portable.gbm").arrayBuffer());
if (data[2] !== 1 || !data[6]) throw Error("expected GBM1 with SFX");
writeFileSync(build + "/portable.h", "static const uint8_t song[] = {" + data.join(",") + "};\n");
const driver = ["gbm.c", "gbm_core.s", "gbm_isr.s", "gbm.h", "gbm_tables.h"];
for (const file of driver) copyFileSync(join(lab, "shared/gbm", file), join(build, file));
copyFileSync("ports/dmg/device.c", build + "/device.c");
const rom = build + "/MusicBench.gb";
const bytes = buildRom({sources: ["device.c", ...driver.slice(0, 3)].map(f => join(build, f)),
                        out: rom, title: "MUSICBENCH"});
if (bytes[0x14d] !== headerChecksum(bytes)) throw Error("invalid cartridge header");
const gb = await createEmulator({rom, symbols: build + "/MusicBench.noi"});
try {
  gb.step(150);
  if (!gb.read("gbm_playing")) throw Error("music did not start");
  gb.step(1200);
  gb.screenshot(build + "/report.ppm");
  const word = (name: string, i=0) => gb.read(name, 2*i) + 256*gb.read(name, 2*i+1);
  if (!gb.read("ready") || gb.read("gbm_playing") || word("ticks") !== 1200 || gb.read("fired") !== 30)
    throw Error("cartridge did not complete the scheduled run");
  const costs = Array.from({length:256}, (_, i) => Array(word("bins", i)).fill(64*i + 32)).flat();
  const mean = Math.round(costs.reduce((a,b) => a+b, 0)/1200);
  if (costs.length !== 1200 || mean !== word("mean_cost") || costs[1188] !== word("p99_cost")
      || costs[1199] !== word("max_cost") || mean <= 32) throw Error("incorrect on-device statistics");
  console.log(JSON.stringify({rom, bytes:bytes.length, frames:costs.length, mean,
                              p99:costs[1188], max:costs[1199], unit:"M-cycles", host:"binjgb"}));
} finally {
  gb.close();
}
