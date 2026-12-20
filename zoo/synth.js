// Render at the same rate as the exported chip clock on a separate thread.
const binary = s => Uint8Array.from(atob(s), c => c.charCodeAt(0));
onmessage = async ({data:t}) => {
  const {instance:{exports:x}} = await WebAssembly.instantiate(binary(t.module));
  const mem = new Uint8Array(x.memory.buffer), rate = 44100, block = t.gbm ? 735 : 1024;
  const base = Number(x.__heap_base || 0), buf = base + 4096, events = buf + block*4;
  if (t.model && x.pm_stream_size() > 4096) throw Error("state too large");
  const rom = binary(t.rom || "");
  if (t.model) mem.set(rom,events+16384);
  else mem.set(binary(t.gbm),x.blob.value);
  const view = new DataView(mem.buffer);
  for (let lane=-1; lane<t.voices.length; lane++) {
    let cursor = 0, ptr;
    if (t.model) {
      const mute = t.bits.reduce((m,b,i)=>lane<0||i===lane ? m : m | 1<<b,0);
      mem.fill(0,base,buf);
      if (!x.pm_stream_init(base,rate,BigInt(t.clock),t.model,BigInt(mute))) throw Error("bad model");
      if (rom.length && !x.pm_stream_memory(base,events+16384,rom.length)) throw Error("DPCM");
      ptr = buf;
    } else {
      x.load_song(lane<0?0:255^(1<<lane));
      ptr = x.render_block();
    }
    const samples = new Int16Array(mem.buffer,ptr,block*2), out = new Float32Array(t.frames*2);
    for(let start=0; start<t.frames; start+=block){
      const n = Math.min(block,t.frames-start);
      if(t.model){
        let count=0;
        while(cursor<t.plan.length && t.plan[cursor][0]<start+n){
          const [at,addr,val]=t.plan[cursor++];
          if(count>=1024) throw Error("event capacity");
          const dst=events+16*count++;
          view.setUint32(dst,at,true);
          view.setUint16(dst+8,addr,true);
          view.setUint8(dst+10,val);
        }
        if(!x.pm_stream_render(base,buf,n,events,count)) throw Error("bad schedule");
      } else if(start) x.render_block();
      for(let j=0;j<n;j++){
        out[start+j]=samples[t.gbm?j:2*j]/32768;
        out[t.frames+start+j]=samples[t.gbm?block+j:2*j+1]/32768;
      }
    }
    postMessage({lane,out},[out.buffer]);
  }
};
