/* PM01 AudioWorklet. Main thread passes a precompiled WebAssembly.Module. */
class ProcMusicProcessor extends AudioWorkletProcessor {
  constructor(options) {
    super();
    const wasm = options.processorOptions?.wasm;
    if (!(wasm instanceof WebAssembly.Module)) throw new Error("missing PM WASM module");
    this.x = new WebAssembly.Instance(wasm).exports;
    this.bytes = new Uint8Array(this.x.memory.buffer);
    this.pcm = new Int16Array(this.x.memory.buffer, this.x.pmw_pcm_ptr(), this.x.pmw_frame_capacity() * 2);
    this.ready = false;
    this.port.onmessage = ({ data }) => this.command(data);
    // Messages sent after node construction can miss frame zero offline.
    const {score, seed, initialSfx} = options.processorOptions;
    if (score) {
      this.command({type: "load", score, seed});
      if (initialSfx) this.command({type: "sfx", name: initialSfx});
    }
  }
  command(data) {
    if (data.type === "load") {
      if (!(data.score instanceof ArrayBuffer)) throw new TypeError("score must be an ArrayBuffer");
      const source = new Uint8Array(data.score);
      if (source.byteLength > this.x.pmw_blob_capacity()) throw new RangeError("score exceeds WASM capacity");
      this.bytes.set(source, this.x.pmw_blob_ptr());
      this.ready = Boolean(this.x.pmw_load(source.byteLength, data.rate ?? sampleRate, data.seed >>> 0));
      this.port.postMessage({ type: "loaded", ok: this.ready });
    } else if (data.type === "sfx") {
      const name = String(data.name);
      if (name.length < 1 || name.length > 15) throw new RangeError("SFX name too long");
      const at = this.x.pmw_name_ptr();
      for (let i = 0; i < name.length; ++i) {
        const code = name.charCodeAt(i);
        if (code < 33 || code > 126) throw new TypeError("SFX names are printable ASCII");
        this.bytes[at + i] = code;
      }
      this.x.pmw_sfx(name.length);
    } else if (data.type === "mask") this.x.pmw_mask(data.mask >>> 0);
    else if (data.type === "mute") this.x.pmw_music(data.on ? 0 : 1);
    else if (data.type === "stop") this.ready = false;
  }
  process(_input, output) {
    const channels = output[0];
    if (!this.ready || channels.length < 2 || channels[0].length > this.x.pmw_frame_capacity()) return true;
    const frames = channels[0].length;
    this.x.pmw_render(frames);
    for (let i = 0, n = 0; i < frames; ++i) {
      channels[0][i] = this.pcm[n++] / 32768;
      channels[1][i] = this.pcm[n++] / 32768;
    }
    return true;
  }
}
registerProcessor("proc-music", ProcMusicProcessor);
