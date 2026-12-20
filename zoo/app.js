'use strict';
const $=id=>document.getElementById(id), tracks=JSON.parse($('tracks').textContent);
$('tracks').remove();
const icons={
 pad:'M8 6H6q-2 0-3 4l-2 8q1 4 5 0l3-3h6l3 3q4 4 5 0l-2-8q-1-4-3-4zM6 10h4m-2-2v4m7-1h.1m2-2h.1',
 play:'M6 3L21 12 6 21Z',pause:'M5 3H10V21H5ZM14 3H19V21H14Z',
 next:'M4 4L16 12 4 20ZM17 4H20V20H17Z',prev:'M20 4L8 12 20 20ZM4 4H7V20H4Z',
 loop:'M16 2l4 4-4 4M20 6H7a4 4 0 0 0-4 4v2m5 10-4-4 4-4m-4 4h13a4 4 0 0 0 4-4v-2',
 volume:'M3 9h4l5-5v16l-5-5H3zM16 8q4 4 0 8M19 5q7 7 0 14',
 silent:'M3 9h4l5-5v16l-5-5H3zM16 9l6 6m0-6-6 6',
 download:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
 code:'M7 6l-6 6 6 6m10-12 6 6-6 6M14 3l-4 18',
 close:'M5 5l14 14M5 19 19 5', bolt:'M14 1L3 14h8l-1 9 11-14h-8z',
 equal:'M2 9h3v7H2zM8 3h3v18H8zM14 6h3v12h-3zM20 10h3v5h-3z'
};
function icon(name,size=20){
 const solid=['play','pause','next','prev','bolt','equal'].includes(name);
 return '<svg width="'+size+'" height="'+size+'" viewBox="0 0 24 24" fill="'+(solid?'currentColor':'none')+'" stroke="'+(solid?'none':'currentColor')+'" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="'+icons[name]+'"/></svg>';
}
document.querySelectorAll('[data-icon]').forEach(el=>el.innerHTML=icon(el.dataset.icon));
lettering($('logo'),['CHIP ZOO'],true);
const synthURL=URL.createObjectURL(new Blob([$('synth').textContent],{type:'text/javascript'}));
const palette=['#b6f877','#ff9d73','#82ceff','#cd9eff','#ffc963','#75e7cb','#f397cc','#efebaf'];
const ctx=new AudioContext({sampleRate:44100}), volume=ctx.createGain();
volume.connect(ctx.destination);
const decodeData=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0));
async function decodeFlac(s){
 const b=await ctx.decodeAudioData(decodeData(s).buffer);
 // Browser decoders can normalize positive 16-bit PCM by 32767 instead of 32768.
 for(let channel=0;channel<b.numberOfChannels;channel++){
   const a=b.getChannelData(channel);
   const sample=a.find(x=>x>.0001 && x<1);
   if(sample && !Number.isInteger(sample*32768)){
     for(let i=0;i<a.length;i++)if(a[i]>0)a[i]=Math.round(a[i]*32767)/32768;
   }
 }
 return b;
}
const clock=s=>Math.floor(s/60)+':'+String(Math.floor(s%60)).padStart(2,'0');
const pad=n=>String(n).padStart(2,'0');
const dialog=document.querySelector('dialog');
let index=0,t,version=0,worker,bank=[],sound,offset=0,started=0,playing=false,wanted=false,mode,speed=1,
    repeat=true,fx,peaks=[],muted=0,solo=-1,lastRow=-1,lastBob=-1,scrubbing=false,fxLight,fxSources=new Set();
function error(e){
 console.error(e);$('status').textContent='Ошибка аудио';wanted=false;buttons();
}
function setVolume(){
 let v=Number($('volume').value);
 volume.gain.setTargetAtTime(v/100,ctx.currentTime,.012);
 $('volume').style.setProperty('--v',v+'%');
 $('speaker').innerHTML=icon(v?'volume':'silent');
}
let lastVol=72;
$('volume').oninput=setVolume;
$('speaker').onclick=()=>{let v=Number($('volume').value);if(v)lastVol=v;$('volume').value=v?0:lastVol;setVolume()};
setVolume();
function trackCard(item,i){
 const b=document.createElement('button');
 b.className='track';
 b.innerHTML='<canvas width="46" height="46"></canvas><span><b>'+item.title+'</b><small>'+item.chip+'</small></span><i>'+icon('equal',17)+'</i>';
 const c=b.firstChild,[r]=brush(c);
 r(0,0,46,46,palettes[i][1]);r(0,25,46,21,palettes[i][2]);animal(c,item,true);
 b.onclick=()=>{ctx.resume(); if(i===(index>>1)) toggle(); else choose(i*2,true)};
 $('list').append(b);
}
tracks.filter((_,i)=>!(i%2)).forEach(trackCard);
function status(){
 $('status').textContent=!bank[0]?'Загрузка…':t.module?'WASM · синтез':'FLAC · стемы';
}
function buttons(){
 $('play').innerHTML=icon(wanted?'pause':'play');
 $('play').setAttribute('aria-label',wanted?'Пауза':'Играть');
 $('save').disabled=!bank[0]; $('fx').disabled=!fx;
 $('switch').disabled=!bank[0];
}
function position(){
 if(!playing)return offset;
 const p=offset+Math.max(0,ctx.currentTime-started)*speed;
 return repeat?p%duration():Math.min(p,duration());
}
function duration(){return t.frames/44100}
function stop(){
 if(sound){
   const old=sound; sound=null;
   for(const {node,gain} of old){
     node.onended=null;
     gain.gain.setTargetAtTime(0,ctx.currentTime,.003);
     node.stop(ctx.currentTime+.022);
   }
 }
 playing=false;
}
function onLane(i){return solo>=0?i===solo:!(muted&(1<<i))}
function enabled(i){
 if(!i)return solo<0&&!muted;
 return (solo>=0||muted!==0)&&onLane(i-1)
}
function rhythmMask(){
 const lanes=t.voices.length;
 // SID multiplexes the third voice, Game Boy borrows the wave channel.
 const drums=isSID()?5:t.gbm?(lanes===4?12:t.key==='playdate'?224:240):
    t.model===203?24:lanes===4?12:176;
 return ((1<<lanes)-1)^drums;
}
$('drums').onclick=()=>{muted=muted===rhythmMask()&&solo<0?0:rhythmMask();solo=-1;mix()};
function mix(){
 $('drums').setAttribute('aria-pressed',solo<0&&muted===rhythmMask());
 document.querySelectorAll('.lane').forEach((el,i)=>{
  el.classList.toggle('off',!onLane(i));
  el.querySelector('button').setAttribute('aria-pressed',Boolean(muted&(1<<i)));
  el.lastChild.setAttribute('aria-pressed',i===solo);
 });
 if(sound) sound.forEach(({gain},i)=>gain.gain.setTargetAtTime(enabled(i)?t.gain:0,ctx.currentTime,.007));
}
function start(){
 stop(); if(!bank[0]||!wanted||scrubbing)return;
 if(offset>=duration())offset=0;
 started=ctx.currentTime+.015;
 sound=bank.map((buffer,i)=>{
   let node=ctx.createBufferSource(),gain=ctx.createGain();
   node.buffer=buffer;node.loop=repeat;node.playbackRate.value=speed;
   node.connect(gain).connect(volume);
   gain.gain.value=0; gain.gain.setTargetAtTime(enabled(i)?t.gain:0,started,.002);
   node.start(started,offset);
   return {node,gain}
 });
 playing=true;
 sound[0].node.onended=()=>{if(!repeat&&wanted) choose((index+1)%tracks.length,true)};
}
function toggle(){
 ctx.resume();wanted=!wanted;
 if(!wanted){offset=position();stop()}else start();
 buttons();
}
function switchTo(i){ctx.resume();choose((i+tracks.length)%tracks.length,true)}
$('play').onclick=toggle;
$('prev').onclick=()=>switchTo(index-1);
$('next').onclick=()=>switchTo(index+1);
$('loop').onclick=()=>{
 offset=position();repeat=!repeat;$('loop').setAttribute('aria-pressed',repeat);
 if(playing)start();
};
$('scrub').oninput=()=>{
 scrubbing=true;stop();offset=+$('scrub').value*duration()/1000;
};
$('scrub').onchange=()=>{scrubbing=false;start()};
$('reset').onclick=()=>{muted=0;solo=-1;mix()};
function effect(){
 if(!fx)return;
 ctx.resume();
 const source=ctx.createBufferSource(),gain=ctx.createGain();gain.gain.value=t.fxgain;
 source.buffer=fx;source.connect(gain).connect(volume);
 if(fxSources.size>=3)fxSources.values().next().value.stop();
 fxSources.add(source);source.onended=()=>fxSources.delete(source);source.start();
 clearTimeout(fxLight);$('fx').classList.add('hit');fxLight=setTimeout(()=>$('fx').classList.remove('hit'),180);
}
$('fx').onclick=effect;
function download(name,blob){
 const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=name;a.click();
 setTimeout(()=>URL.revokeObjectURL(a.href),5000);
}
$('source').onclick=()=>{$('filename').textContent=t.filename;dialog.querySelector('pre').textContent=t.gbm?JSON.stringify(JSON.parse(t.source),null,2):t.source;dialog.showModal()};
$('file').onclick=()=>download(t.filename,new Blob([t.source],{type:'text/plain;charset=utf-8'}));
$('close').onclick=()=>dialog.close();
dialog.onclick=e=>{if(e.target===dialog)dialog.close()};
function wav(n,rate){
 const bytes=new ArrayBuffer(44+4*n), view=new DataView(bytes);
 const ascii=(i,s)=>Array.from(s).forEach((ch,j)=>view.setUint8(i+j,ch.charCodeAt(0)));
 const u=(i,v)=>view.setUint32(i,v,true),h=(i,v)=>view.setUint16(i,v,true);
 ascii(0,'RIFF');u(4,36+n*4);ascii(8,'WAVEfmt ');u(16,16);h(20,1);h(22,2);u(24,rate);u(28,4*rate);h(32,4);h(34,16);ascii(36,'data');u(40,n*4);
 return bytes;
}
$('save').onclick=()=>{
 // Export the selected mix at the playback speed. Master volume is monitoring only.
 const n=Math.floor(t.frames/speed), bytes=wav(n,44100), view=new DataView(bytes);
 const selected=bank.filter((_,i)=>enabled(i));
 for(let ch=0;ch<2;ch++){
    const arrays=selected.map(b=>b.getChannelData(Math.min(ch,b.numberOfChannels-1)));
    for(let i=0;i<n;i++){
      const at=i*speed,j=Math.floor(at);let sum=0;
      for(const a of arrays)sum+=a[j]+((a[j+1]??a[j])-a[j])*(at-j);
      view.setInt16(44+4*i+2*ch,Math.max(-32768,Math.min(32767,Math.round(sum*32768*t.gain))),true)
    }
 }
 download(t.key+'-'+(mode||'mix')+'.wav',new Blob([bytes],{type:'audio/wav'}));
};
document.addEventListener('keydown',e=>{
 if(e.ctrlKey||e.altKey||e.metaKey||dialog.open||$('game').open||e.repeat)return;
 if(e.code==='Space'){e.preventDefault();toggle()}
 if(e.code==='KeyF')effect();
 if(e.target.tagName==='INPUT')return;
 if(e.code==='ArrowRight')switchTo(index+1);
 if(e.code==='ArrowLeft')switchTo(index-1);
});
function buildMixer(){
 $('mixer').replaceChildren();
 t.voices.forEach((name,i)=>{
   const el=document.createElement('div'); el.className='lane';el.style.setProperty('--c',palette[i]);
   el.innerHTML='<label>'+name+'</label><div class="meter"><div></div></div><button title="Заглушить '+name+'">M</button><button title="Соло '+name+'">S</button>';
   el.querySelector('button').onclick=()=>{muted^=1<<i;solo=-1;mix()};
   el.lastChild.onclick=()=>{solo=solo===i?-1:i;mix()};
   $('mixer').append(el);
 });
 $('roll').style.setProperty('--n',t.voices.length);mix();
}
function synthesise(){
 const w=worker=new Worker(synthURL), tr=t;
 return new Promise((resolve,reject)=>{
    const result=[];
    w.onmessage=({data:{lane,out}})=>{
       const b=ctx.createBuffer(2,tr.frames,44100);
       b.copyToChannel(out.subarray(0,tr.frames),0);
       b.copyToChannel(out.subarray(tr.frames),1);
       result.push(b);
       if(result.length===tr.voices.length+1){w.terminate();resolve(result)}
    };
    w.onerror=e=>{w.terminate();reject(Error(e.message))};
    w.postMessage({...tr,model:mode});
 });
}
async function choose(i,play,alternate=0){
 const ticket=++version;
 stop();worker?.terminate();fxSources.forEach(s=>s.stop());fxSources.clear();
 index=i;t=tracks[i];bank=[];fx=null;peaks=[];mode=alternate||t.model;
 wanted=play;speed=1;scrubbing=false;lastBob=lastRow=-1;
 if(!alternate){offset=0;muted=0;solo=-1}
 document.documentElement.style.setProperty('--accent',t.color);
 const pair=i>>1;
 [...$('list').children].forEach((b,j)=>{
   b.classList.toggle('active',pair===j);b.setAttribute('aria-pressed',pair===j);
   b.querySelector('b').textContent=tracks[pair===j?i:j*2].title;
 });
 [...$('sides').children].forEach((b,j)=>{
   const k=pair*2+j;
   b.innerHTML='<span>'+(j?'B':'A')+'</span>'+tracks[k].title;
   b.setAttribute('aria-pressed',i===k);
   b.onclick=()=>{if(k!==index)switchTo(k)};
 });
 if(innerWidth<=900){
    const list=$('list'),b=list.children[pair];
    list.scrollLeft=b.offsetLeft-list.offsetLeft-(list.clientWidth-b.clientWidth)/2;
 }
 $('model').textContent=isSID()?'SID '+mode:t.chip;
 $('machine').textContent=t.system;
 $('tags').innerHTML=t.genre+' <span>●</span> '+t.bpm+' BPM <span>●</span> <em style="font-style:normal">'+t.voices.length+' CH</em>';
 $('duration').textContent=clock(duration());
 $('fxname').textContent='SFX · '+t.effect;
 $('switch').textContent=isSID()?'⇄ SID '+(mode===6581?8580:6581):t.gbm?'↓ GBM':'Темп ×1';
 $('switch').title=isSID()?'Послушать партитуру на другой ревизии SID':t.gbm?'Скачать банк GBM':'Сменить скорость и высоту ленты';
 $('switch').onclick=()=>{
    if(isSID()){offset=position();choose(i,wanted,mode===6581?8580:6581)}
    else if(t.gbm)download(t.key + '.gbm',new Blob([decodeData(t.gbm)]));
    else{offset=position();speed=speed===1?1.25:speed===1.25 ? .75 : 1;$('switch').textContent='Темп ×'+speed;if(playing)start()}
 };
 lettering($('title'),t.title.split(' '));$('title').setAttribute('aria-label',t.title);
 landscape($('land'),t,pair);buildMixer();buttons();status();
 try{
    const [a,b]=await Promise.all([t.module?synthesise():Promise.all(t.layers.map(decodeFlac)),decodeFlac(t.fx)]);
    if(ticket!==version)return;
    if(a.some(buf=>buf.length!==t.frames))throw Error('Frame count mismatch');
    fx=b;bank=a;
    const p=bank[0].getChannelData(0);
    for(let j=0;j<260;j++){
       let power=0;
       for(let k=Math.floor(p.length*j/260);k<p.length*(j+1)/260;k+=8)power+=p[k]*p[k];
       peaks.push(Math.sqrt(power));
    }
    const top=Math.max(...peaks)||1;peaks=peaks.map(v=>v/top);
    status();buttons();start();
 }catch(e){if(ticket===version)error(e)}
}
function isSID(){return mode===6581||mode===8580}
const pitch=n=>n===255?'–––':!n?'···':['C-','C#','D-','D#','E-','F-','F#','G-','G#','A-','A#','B-'][n%12]+(Math.floor(n/12)-1);
let lastDraw=-1,lastTime=-1,lastWidth=0,lastBank,wasPlaying;
function draw(ts){
 requestAnimationFrame(draw);
 if(ts-lastDraw<30)return;
 lastDraw=ts;
 const time=position(),fraction=time/duration(),len=t.notes[0].length;
 let row=Math.min(len-1,Math.floor(fraction*len));
 if(t.times){
   while(row>0&&t.times[row]>time)row--;
   while(row+1<len&&t.times[row+1]<=time)row++;
 }
 $('pos').textContent=clock(time);
 if(!scrubbing)$('scrub').value=1000*fraction;
 if(row!==lastRow){
   lastRow=row;$('bar').textContent='ТАКТ '+pad(1+(row>>4))+' / '+pad(len/16);
   let html='';
   for(let n=-3;n<=3;n++){
     const p=(row+n+len)%len;
     html+='<div class="row '+(!n?'current':'')+'"><span>'+pad(p%16)+'</span>';
     t.notes.forEach((v,i)=>{html+='<span style="color:'+(v[p]===255?'#86889c':v[p]?palette[i]:'inherit')+'">'+pitch(v[p])+'</span>'});
     html+='</div>';
   }
   $('roll').innerHTML=html;
   let line=t.cmds[row];
   for(let back=1;back<=3&&!line.length&&row>=back;back++)line=t.cmds[row-back];
   const labels=line.map(cmd=>cmd.replace(/GLIDE (\d+)/,(_,n)=>'GLIDE '+pitch(+n)));
   $('commands').textContent=labels.join('  ·  ')||'—';
   $('commands').title=line.join('  ·  ');
 }
 const bob=playing&&row%4<2?1:0, blink=ts%4300<120;
 if(lastBob!==bob+2*blink){
   $('star').getContext('2d').clearRect(0,0,360,126);animal($('star'),t,false,bob,blink);lastBob=bob+2*blink;
 }
 const c=$('wave'),w=c.clientWidth,h=c.clientHeight;
 if(c.width!==w||c.height!==h){c.width=w;c.height=h}
 if(!playing && wasPlaying===playing && lastBank===bank && lastTime===time && lastWidth===w)return;
 lastBank=bank;wasPlaying=playing;lastTime=time;lastWidth=w;
 const g=c.getContext('2d');g.clearRect(0,0,w,h);
 for(let j=0;j<w;j+=4){
    const v=peaks[Math.floor(j/w*peaks.length)]||0;
    const y=Math.round(1+v*(h/2-2));g.fillStyle=j<=w*fraction?t.color:'#565967';g.fillRect(j,h/2-y,2,y*2);
 }
 g.fillStyle=t.color;g.fillRect(Math.floor(w*fraction),0,2,h);
 document.querySelectorAll('.meter div').forEach((el,i)=>{
   let v=0;
   if(bank.length){
     const a=bank[i+1].getChannelData(0),b=bank[i+1].getChannelData(bank[i+1].numberOfChannels-1);
     const start=playing?Math.floor(time*44100):0;
     const end=playing?Math.min(start+1100,a.length):a.length;
     for(let j=start;j<end;j+=playing?8:3200)v=Math.max(v,Math.abs(a[j]),Math.abs(b[j]));
   }
   el.style.transform='scaleX('+Math.min(1,Math.sqrt(v*t.gain*1.7))+')';
 });
}
choose(Math.max(0,tracks.findIndex(song=>song.key===location.hash.slice(1))),false);
requestAnimationFrame(draw);
