# ChipAgent WebAssembly

`python web/build.py` emits `build/web/pm.wasm` and a self-contained
`build/web/lanterns.pmb` and `build/web/glass.pmb` for the demo. It contains the same C99
renderer as `native/pm.c`, has no imports, and reserves exactly 128 KiB of
linear memory. The module does not use a heap or `memory.grow`.

The fixed memory regions are 82,796 bytes for an entire legal PM01 or PM02 file and
4096 stereo s16le frames. The JavaScript host must copy the score into
`pmw_blob_ptr()`, call `pmw_load(bytes, rate, seed)`, then call
`pmw_render(frames)` and read the interleaved output at `pmw_pcm_ptr()`.
`pmw_render` and `pmw_sfx` return zero until a successful load. Scores remain
inside WASM memory, so a failed reload leaves the renderer stopped.

`pm-worklet.js` accepts `load`, `sfx`, `mask`, `mute`, and `stop` messages.
The main thread compiles WASM and loads the worklet before audio starts. Its
`process()` path has no fetch, allocation, or memory growth. The browser demo
is deliberately a tiny user-gesture entry point. After building, run
`python -m http.server 8119 --bind 127.0.0.1 --directory build/web` and open
http://127.0.0.1:8119/. The optional `python tests/browser_audio.py` uses
Playwright and Chrome to compare OfflineAudioContext with C from frame zero.

Run `python -m unittest discover -s tests -p test_wasm.py -v` for native/WASM
PCM parity at 44.1 and 48 kHz, two seeds, event boundaries, and block sizes.
The automated check uses Node's WebAssembly engine. Interactive browser audio
needs a browser served from an HTTP origin and has not been automated here.
