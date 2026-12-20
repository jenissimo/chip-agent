import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from pmusic.compiler import compile_text
from pmusic.host import Player, ROOT


WASM = ROOT / "build" / "web" / "pm.wasm"


def wasm_pcm(score, rate, seed, frames, events, block):
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "score.pmb"
        path.write_bytes(score)
        return subprocess.check_output([
            "node", ROOT / "web" / "run.mjs", WASM, path, str(rate), str(seed),
            json.dumps(events), str(frames), str(block),
        ], cwd=ROOT)


def native_pcm(score, rate, seed, frames, events, block):
    return b"".join(Player(score, rate, seed).chunks(frames, events, block))


class WasmTests(unittest.TestCase):
    def test_patch_release_and_repeat(self):
        score = compile_text((ROOT / "examples/glass.pm").read_text(encoding="utf-8"))
        for rate in (44100, 48000):
            events = [(rate // 3, "pearl"), (rate * 3 + 123, "pearl")]
            expected = native_pcm(score, rate, 41, rate * 11, events, 127)
            self.assertEqual(wasm_pcm(score, rate, 41, rate * 11, events, 2048), expected)

    @classmethod
    def setUpClass(cls):
        subprocess.run([sys.executable, ROOT / "web" / "build.py"], cwd=ROOT, check=True)

    def test_pcm_matches_native_across_event_and_block_boundaries(self):
        score = compile_text("""
            tempo 137
            rows 3
            voice lead saw 91
            voice noise noise 48
            pattern A
              lead A4?63 . C5
              noise C4 . C3
            end
            pattern B
              lead E5 . -
              noise C3 . -
            end
            play A|B A
            sfx hit triangle 84 5 37
              A5 . E5 -
            end
        """)
        events = [(173, "hit"), (5021, "hit")]
        for rate in (44100, 48000):
            for seed in (1, 998244353):
                frames = rate // 2 + 613
                expected = native_pcm(score, rate, seed, frames, events, 127)
                self.assertEqual(wasm_pcm(score, rate, seed, frames, events, 127), expected)
                self.assertEqual(wasm_pcm(score, rate, seed, frames, events, 2048), expected)

    def test_exports_fixed_memory_and_rejects_bad_load(self):
        script = """
          const fs = require('fs');
          const m = new WebAssembly.Module(fs.readFileSync(process.argv[1]));
          const x = new WebAssembly.Instance(m).exports;
          if (x.memory.buffer.byteLength !== 131072) throw Error('memory changed');
          if (x.pmw_blob_capacity() < 74476 || x.pmw_load(0, 44100, 1) !== 0 || x.pmw_render(1) !== 0) throw Error('gate');
          process.stdout.write(String(x.pmw_frame_capacity()));
        """
        output = subprocess.check_output(["node", "-e", script, WASM], cwd=ROOT, text=True)
        self.assertEqual(output, "4096")

    def test_accepts_largest_legal_scores(self):
        # 12 + 128 order bytes + 32*8*64 cells + 32*(19 + 64 cells).
        script = """
          const fs = require('fs'), m = new WebAssembly.Module(fs.readFileSync(process.argv[1]));
          const x = new WebAssembly.Instance(m).exports, n = 74476, b = new Uint8Array(n+32*260);
          b.set([80,77,48,49,120,0,64,32,32,8,64,0]);
          let at = 12 + 128;
          for (let i = 0; i < 32*8*64; ++i, at += 4) b[at + 3] = 100;
          for (let effect = 0; effect < 32; ++effect) {
            const name = 's' + effect; for (let j = 0; j < name.length; ++j) b[at + j] = name.charCodeAt(j);
            b[at + 17] = 1; b[at + 18] = 64; at += 19;
            for (let row = 0; row < 64; ++row, at += 4) b[at + 3] = 100;
          }
          if (at !== n || b.length !== x.pmw_blob_capacity()) throw Error('layout');
          new Uint8Array(x.memory.buffer).set(b, x.pmw_blob_ptr());
          if (!x.pmw_load(n, 48000, 1) || !x.pmw_render(4096)) throw Error('max PM01 rejected');
          b[3] = 50; b[11] = 32;
          for (let i = 0; i < 32; ++i) {
            b.set([10,64,255,255], at); at += 4;
            for (let step = 0; step < 64; ++step, at += 4) b.set([1,1,0,80], at);
          }
          new Uint8Array(x.memory.buffer).set(b, x.pmw_blob_ptr());
          if (!x.pmw_load(at, 48000, 1) || !x.pmw_render(4096)) throw Error('max PM02 rejected');
        """
        subprocess.run(["node", "-e", script, WASM], cwd=ROOT, check=True)
