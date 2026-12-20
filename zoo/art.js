// Small bitmap alphabet drawn on a seven-row grid.
const glyphs={
 A:[14,17,17,31,17,17,17], B:[30,17,17,30,17,17,30], C:[15,16,16,16,16,16,15],
 D:[30,17,17,17,17,17,30], E:[31,16,16,30,16,16,31], F:[31,16,16,30,16,16,16],
 G:[15,16,16,23,17,17,15], H:[17,17,17,31,17,17,17], I:[7,2,2,2,2,2,7],
 J:[31,2,2,2,2,18,12], K:[17,18,20,24,20,18,17], L:[16,16,16,16,16,16,31],
 M:[17,27,21,21,17,17,17], N:[17,25,25,21,19,19,17], O:[14,17,17,17,17,17,14],
 P:[30,17,17,30,16,16,16], Q:[14,17,17,17,21,18,13], R:[30,17,17,30,20,18,17],
 S:[15,16,16,14,1,1,30], T:[31,4,4,4,4,4,4], U:[17,17,17,17,17,17,14],
 V:[17,17,17,17,17,10,4], W:[17,17,17,21,21,21,10], X:[17,17,10,4,10,17,17],
 Y:[17,17,10,4,4,4,4], Z:[31,1,2,4,8,16,31]
};
function lettering(canvas,lines,logo=false){
  let width=0;
  const walk=draw=>lines.forEach((line,i)=>{
    let x=0;
    for(const ch of line.toUpperCase()){
      if(ch===' '){x+=5;continue}
      const w=ch==='I'?3:5;
      glyphs[ch].forEach((row,y)=>{
        for(let j=0;j<w;j++)if(row&(1<<(w-1-j))) draw(x+j*2,i*18+y*2,x>49);
      });
      x+=w*2+3;
    }
    width=Math.max(width,x-2);
  });
  walk(()=>{});
  canvas.width=width;canvas.height=lines.length*18-4;
  const c=canvas.getContext('2d');
  walk((x,y,right)=>{c.fillStyle=logo&&right?'#c0ff79':'#fffef4';c.fillRect(x,y,3,2)});
}
function brush(c){
 const ctx=c.getContext('2d');
 const rect=(x,y,w,h,color)=>{ctx.fillStyle=color;ctx.fillRect(Math.round(x),Math.round(y),Math.round(w),Math.round(h))};
 function egg(x,y,w,h,color){
   for(let i=-h;i<=h;i++){
     const dx=Math.round(w*Math.sqrt(1-(i/(h+.24))**2));
     rect(x-dx,y+i,2*dx+1,1,color)
   }
 }
 return [rect,egg];
}
const coats={
 frog:['#b9f766','#60c962','#209763','#f8ffb1'], tiger:['#ffa444','#ed6239','#c84038','#fff1c4'],
 bunny:['#fff7e0','#ffb5c8','#c074ad','#fffaf4'],bear:['#dbb07b','#ae794f','#724656','#ffe6b5'],
 owl:['#aeebff','#659efa','#7153c4','#edf9ed'],duck:['#ffe667','#f9ac43','#dd6946','#fff7c1'],
 cat:['#8794bd','#56557c','#493d68','#eee8fc'],bat:['#c9a2ff','#865dd2','#553993','#ffd8e9'],
 panda:['#fff6df','#f4d8ab','#98858d','#fffbed']
};
function animal(c,t,small=false,bob=0,blink=false){
 const a=t.animal,[light,mid,shade,cream]=coats[a],ink='#15142e',pink='#ff8282';
 const [R,E]=brush(c),ctx=c.getContext('2d');
 ctx.save();
 if(small){ctx.translate(23,23);ctx.scale(1,1)}
 else {ctx.translate(267,68+bob);ctx.scale(2,2)}
 const oval=(x,y,w,h,col)=>{E(x,y,w,h,ink);E(x,y,w-1,h-1,col)};
 const frog=a==='frog', cat=['cat','tiger','bat','owl'].includes(a), panda=a==='panda',duck=a==='duck';
 if(!small){
   oval(1,25,16,15,shade);oval(1,24,13,14,mid);E(0,24,9,10,cream);
 }
 // Padded headband and ears, all drawn on the same pixel grid.
 E(0,-3,19,16,ink);E(0,-3,17,15,'#7773b5');E(0,-2,16,13,ink);
 for(const s of [-1,1]){
   if(cat){
     for(let i=0;i<12;i++){
       const w=1+i;
       R(s<0?-15:16-w,-17+i,w,1,ink);
       if(i>1)R(s<0?-14:17-w,-17+i,w-2,1,light);
       if(i>4)R(s<0?-13:19-w,-17+i,w-5,1,pink);
     }
   }else if(a==='bunny'){
      oval(8*s,-15,5,small?8:12,light);E(8*s,-16,2,small?5:8,pink);
   }else if(!frog&&!duck){
      oval(12*s,-11,6,6,panda?ink:mid);E(12*s,-10,3,3,panda?'#4c4462':pink);
   }
 }
 oval(0,0,17,14,shade); E(-1,-1,15,12,mid);E(-2,-3,14,10,light);
 if(frog){
   for(const s of [-1,1]){oval(s*9,-9,7,7,light);E(s*9,-8,6,6,light)}
   R(-13,-7,27,6,light);
 }
 if(a==='tiger'){
    for(let q of [-5,0,5]){R(q-1,-12,3,4,ink);R(q,-8,1,2,ink)}
    for(let s of [-1,1]){R(s*12-2,0,5,2,ink);R(s*12-1,4,4,2,ink)}
 }
 if(a==='owl')for(let s of [-1,1]) E(7*s,-2,7,8,cream);
 if(a==='cat'||a==='bat') {R(-4,-11,2,5,mid);R(1,-11,2,3,mid)}
 E(-1,7,frog?13:9,5,cream);
 for(const s of [-1,1]){
   const x=s*(frog?9:7)-1,y=frog?-8:-3;
   if(panda)E(x,y,5,5,ink);
   if(frog||a==='owl')E(x,y,5,5,'#fffde0');
   if(blink){R(x-3,y,7,1,ink);R(x-2,y-1,5,1,ink)}
   else{E(x-1,y,3,4,ink);R(x-2,y-2,2,2,'#ffffff');R(x+1,y+1,1,1,'#b8d9ff')}
   if(!['tiger','owl'].includes(a))R(s*11-3,frog?0:3,5,2,pink);
 }
 if(frog){
   R(-3,-2,1,2,shade);R(1,-2,1,2,shade);
   R(-6,4,11,1,ink);R(-8,3,2,1,ink);R(5,3,2,1,ink);
   R(-5,5,9,2,ink);R(-4,7,7,1,ink);R(-3,6,5,1,pink);
 }else if(duck||a==='owl'){
   oval(-2,4,duck?10:4,3,'#ff8547');R(-7,4,duck?13:0,1,'#ba4938');
 }else{
   E(-1,3,2,1,ink);R(-1,4,1,3,ink);R(-4,7,3,1,ink);R(0,7,3,1,ink);
   if(cat){R(-15,5,7,1,ink);R(8,5,7,1,ink);R(-14,8,5,1,ink);R(9,8,5,1,ink)}
 }
 // Chunky stereo headphones.
 for(const s of [-1,1]){
   const x=18*s;
   R(x-3,-6,7,14,ink);R(x-4,-4,9,10,ink);
   R(x-2,-5,5,12,'#514875');R(x-2,-4,4,9,'#22223d');
   R(x+s-2,-3,4,8,frog?'#ff8c48':t.color);
   R(x+s-2,-3,3,2,'#fff1bb');R(x+s-2,4,4,1,'#c34b54');
 }
 ctx.restore();
 if(!small){
   // Sampler, pitch wheel, coloured pads and black keys.
   R(211,105,112,20,ink);R(207,111,120,14,ink);R(211,109,112,11,'#766499');R(214,107,105,5,'#454269');
   for(let i=0;i<14;i++)R(214+6*i,113,5,8,i===5&&bob?'#ff9e57':'#ffe6cd');
   for(let i of [0,1,3,4,5,7,8,10,11,12])R(218+6*i,112,3,5,ink);
   for(let i=0;i<3;i++) for(let j=0;j<2;j++) R(300+6*i,112+j*5,5,4,[t.color,'#ff8c68','#a490ff'][(i+j)%3]);
   for(const x of [239,289]){oval(x,106+bob,10,5,mid);E(x-1,105+bob,8,3,light);R(x-4,107+bob,2,3,shade);R(x+2,107+bob,2,3,shade)}
 }
}
const palettes=[
 ['#282553','#894e98','#fa7d80','#ffcd79','#944678','#493568','#20234a','#2a8393'],
 ['#0e3862','#1879ad','#6ec6cc','#ffd282','#14809a','#346486','#222950','#24c1b2'],
 ['#623a8c','#d36398','#ffa585','#ffe5a8','#d47393','#884e99','#4a376a','#ac69a8'],
 ['#243d38','#507656','#a4bd64','#e9f392','#729749','#486947','#233c39','#7d9d53'],
 ['#161d4b','#304299','#4e95eb','#7bf5ee','#4b72bc','#463d91','#252359','#3474b1'],
 ['#284982','#6e83d0','#df99ac','#ffdf8c','#bd6784','#71589b','#322c60','#4f8dbd'],
 ['#221c41','#513567','#bd5367','#ffa35b','#884460','#502b50','#241f39','#ac5967'],
 ['#19123a','#473989','#9663df','#ff9be0','#713bb6','#422f84','#241d51','#6545b0'],
 ['#342848','#805371','#ef8e68','#ffe589','#c95770','#643657','#2b243d','#e46951']
];
function landscape(canvas,t,index){
 const [r,e]=brush(canvas),p=palettes[index];
 let seed=932+index;
 function rnd(n){seed=(seed*16807)%2147483647;return Math.floor(n*seed/2147483647)}
 const ctx=canvas.getContext('2d'),sky=ctx.createLinearGradient(0,0,0,87);
 p.slice(0,4).forEach((color,i)=>sky.addColorStop(i/3,color));r(0,0,360,126,sky);
 for(let i=0;i<95;i++){
    const x=rnd(360),y=rnd(48);
    r(x,y,1,1,'#fff4ca');if(i%12===1){r(x-2,y,5,1,'#ffe0ba');r(x,y-2,1,5,'#fff4db')}
 }
 const sunX=index===4||index===7?302:202;
 e(sunX,49,32,32,'#ffb98144');e(sunX,49,27,27,'#ffe6a4');e(sunX,47,25,25,'#fff2bb');
 for(let i=0;i<5;i++)r(sunX-28,53+i*5,56,i<3?1:2,p[2]);
 for(let i=0;i<24;i++){
   let x=rnd(380)-22,y=22+rnd(48);
   for(let j=0;j<6;j++){
     const w=4+rnd(20),h=1+rnd(4);
     r(x,y-h,w,h,'#ffc19a');r(x,y,w+3,2,'#d17693');x+=rnd(10);y+=rnd(3)-1;
   }
 }
 const urban=[1,4,6].includes(index);
 for(let layer=0;layer<3;layer++){
   let y=0;
   for(let x=0;x<360;x++){
     if(urban){
       if(x%8===0){
         let b=46+layer*10+rnd(25);
         r(x,b,9,94-b,p[layer+4]);r(x+3,b-rnd(7),3,9,p[layer+4]);
         for(let j=b+3;j<90;j+=4)for(let k=1;k<7;k+=3)if(!rnd(3))r(x+k,j,2,1,t.color)
       }
     }else{
       y=Math.max(-5,Math.min(5,y+rnd(3)-1));
       let h=61+layer*12+Math.sin(x/20+layer*2+index)*10+Math.sin(x/8)*4+y;
       r(x,h,1,98-h,p[layer+4]);
       if(layer===2 && x%4===0){
         const a=3+rnd(10);
         for(let j=0;j<a;j++)r(x-(j>>2),h-a+j,1+(j>>2)*2,1,p[6])
       }
     }
   }
 }
 r(0,91,360,35,p[7]);r(0,91,360,2,p[3]);
 for(let i=0;i<490;i++){
   const x=rnd(360), y=93+rnd(35);
   r(x,y,2+rnd(13),1,Math.abs(x-sunX)<26+rnd(16)?p[3]:[p[6],p[2],p[5]][rnd(3)])
 }
 for(let i=0;i<85;i++){
   const x=rnd(360),h=Math.max(4,Math.abs(210-x)*.14+rnd(10));
   e(x,126,9,Math.round(h),p[6]);
   if(i%2===0){r(x,126-h,1,6,t.color);r(x-1,124-h,3,2,index%2?'#ffba67':'#ff8b87')}
 }
 for(const [x,y] of [[206,27],[329,51],[311,16]]){
   r(x,y,2,9,'#261d45');r(x,y,6,3,'#261d45');e(x-2,y+8,3,2,'#261d45');
   r(x,y,1,8,'#ffe185');r(x,y,5,2,'#ffe185');r(x-4,y+7,5,2,'#ffe185')
 }
}
