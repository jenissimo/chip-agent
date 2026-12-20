const game=$('game'),states=[...$('states').children],sounds=[...$('sounds').children];
const engine=WebAssembly.compile(decodeData('@@scene@@'));
let ac,node,liveModule,prior=false,target=0,stepOn=false,phase=-1,side=1;
function fortress(p){
  const [r,e]=brush($('castle'));
  const [sky,mist,sun,wall,side]=[
    ['#373568','#7369a3','#efce9f','#232040','#514171'],
    ['#793d68','#d97569','#ffeebe','#361d41','#71314c'],
    ['#822338','#e2493d','#ffca54','#28132d','#682237'],
    ['#1c7374','#8aca8b','#fffaac','#163747','#33817a']
  ][p];
  r(0,0,320,90,sky);r(0,42,320,48,mist);e(189,36,22,22,sun);
  for(let i=0;i<58;i++)r(i*89%320,i*77%36,1,1,sun);
  for(let x=0;x<320;x++) r(x,57+7*Math.sin(x/18)+4*Math.cos(x/7),1,32,side);
  for(const [x,y,w] of [[195,42,20],[213,54,70],[233,20,29],[278,39,24]]){
    r(x,y,w,90-y,wall);r(x+2,y+2,w-9,54,side);
    for(let a=0;a<w;a+=7)r(x+a,y-4,4,6,wall);
    for(let a=5;a<w-3;a+=7)for(let b=y+7;b<76;b+=14)r(x+a,b,2,6,sun);
  }
  r(247,2,1,19,wall);r(248,3,12,7,p===3?'#c1ff8d':'#ff685b');
  r(0,78,320,12,wall);e(247,79,10,15,wall);
  for(let i=0;i<320;i++)r(i,84+2*Math.sin(i/20),1,2,mist);
  $('now').textContent=states[p].textContent;
}
function report({data}){
 if(data.log){
   // Replay accepted events only, on the exact worklet frame, off the audio thread.
   const x=new WebAssembly.Instance(liveModule).exports;
   if(!x.begin())throw Error('scene init');
   const bytes=wav(data.frames,48000), out=new Int16Array(bytes,44), src=new Int16Array(x.memory.buffer);
   let at=0;
   for(const [end,op,value] of data.log.concat([[data.frames]])){
     while(at<end){
       const n=Math.min(1024,end-at), ptr=x.render(n)>>1;
       out.set(src.subarray(ptr,ptr+n*2),at*2);at+=n;
     }
     if(op!==undefined)x.command(op,value);
   }
   download('fortress-live.wav',new Blob([bytes],{type:'audio/wav'}));return;
 }
 if(data.phase!==phase){
   phase=data.phase;fortress(phase);
   if(phase===3){if(stepOn)march(false);node.port.postMessage([[4,0]])}
 }
 const beat=Math.floor(data.at/24000)%4;
 [...$('beats').children].forEach((el,i)=>el.classList.toggle('lit',i===beat));
 $('elapsed').textContent=clock(Math.min(180,data.at/48000))+' / 3:00';
 $('cue').textContent=phase===3?'Победа! Нажми ↻ для новой игры.':phase===target?
 'Меняй уровень угрозы. Музыка подстроится на границе доли или такта.':
 'Следующая секция → '+states[Math.min(phase+1,Math.max(phase-1,target))].textContent;
 $('bounce').disabled=!data.at;
}
function aim(i){
 if(!node||phase===3)return;
 target=i;
 states.forEach((b,k)=>b.setAttribute('aria-pressed',i===k));
 node.port.postMessage([[0,[0,45,85,95][i]],[1,i===3?100:0]]);
}
function march(on){
 stepOn=on; sounds[1].setAttribute('aria-pressed',on);
 node.port.postMessage([[on?3:5,0]]);
}
states.forEach((b,i)=>b.onclick=()=>aim(i));
sounds[0].onclick=()=>node.port.postMessage([[2,(side*=-1)*36]]);
sounds[1].onclick=()=>march(!stepOn);
sounds[2].onclick=()=>node.port.postMessage([[4,0]]);
$('bounce').onclick=()=>node.port.postMessage('save');
$('restart').onclick=()=>{
 node.port.postMessage('reset');phase=-1;stepOn=false;
 sounds[1].setAttribute('aria-pressed',false);aim(0);
};
$('live').onclick=async()=>{
 prior=wanted;if(prior)toggle();
 fxSources.forEach(s=>s.stop());
 game.showModal();
 states.concat(sounds,[$('restart')]).forEach(b=>b.disabled=true);
 $('now').textContent='Загрузка…';
 $('bounce').disabled=true;
 const local=ac=new AudioContext({sampleRate:48000});
 const url='data:text/javascript;charset=utf-8,'+encodeURIComponent($('worklet').textContent);
 try{
   await local.resume();
   await local.audioWorklet.addModule(url);
   liveModule=await engine;
   if(!game.open||local!==ac)return;
   node=new AudioWorkletNode(local,'fortress',{outputChannelCount:[2],processorOptions:{module:liveModule}});
   node.port.onmessage=report;
   const gain=local.createGain();gain.gain.value=1.6*Number($('volume').value)/100;
   node.connect(gain).connect(local.destination);
   states.concat(sounds,[$('restart')]).forEach(b=>b.disabled=false);
   $('restart').click();
 }catch(e){if(game.open){$('now').textContent='AudioWorklet недоступен';console.error(e)}}
};
$('quit').onclick=()=>game.close();
game.onclose=()=>{if(node){node.port.onmessage=null;node.disconnect()}node=null;ac.close();if(prior)toggle()};
