"use strict";
(()=>{
const app=document.getElementById('aplicacao');
const stage=document.querySelector('.mascot-stage'),canvas=document.getElementById('mascotCanvas');
const ctx=canvas.getContext('2d'),W=canvas.width,H=canvas.height;
if(!ctx)return;
let paused=window.matchMedia('(prefers-reduced-motion: reduce)').matches;
let sceneClock=0,lastTime=null,animation=null,ready=false;
const flightItems=Array.from(document.querySelectorAll('#perspectiveWorld .flight')).map(el=>({el,end:+el.dataset.end,duration:+el.dataset.duration,phase:+el.dataset.phase,alpha:+el.dataset.alpha}));
const origin={x:865,y:420};
function smooth(a,b,x){const t=Math.max(0,Math.min(1,(x-a)/(b-a)));return t*t*(3-2*t);}
function paintScene(){
 for(const o of flightItems){const t=(sceneClock/o.duration+o.phase)%1;
 const k=.095+(o.end-.095)*(Math.expm1(t*2.05)/Math.expm1(2.05));
 const fade=smooth(.01,.25,t)*(1-smooth(.82,1,t));
 o.el.setAttribute('transform',`translate(${origin.x} ${origin.y}) scale(${k.toFixed(4)}) translate(${-origin.x} ${-origin.y})`);
 o.el.setAttribute('opacity',(o.alpha*fade).toFixed(3));}
}
const assets={"neutral": 0, "wink": 1, "look": [2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50], "thinking": [51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 75, 76, 77, 78, 79, 80, 81, 82, 83, 84, 85, 86, 87, 88, 89, 90, 91, 92, 93, 94, 95, 96, 97, 98, 99], "look-right": [0, 100, 101, 102, 103, 104, 105, 106, 107, 108, 109, 110, 111, 112, 113, 114], "look-left": [0, 115, 116, 117, 118, 119, 120, 121, 122, 123, 124, 125, 126, 127, 128, 129], "thinking-right": [0, 130, 131, 132, 133, 134, 135, 136, 137, 138, 139, 140, 141, 142, 143, 144], "thinking-left": [0, 145, 146, 147, 148, 149, 150, 151, 152, 153, 154, 155, 156, 157, 158, 159]},sources=["/assets/mascote/000.webp", "/assets/mascote/001.webp", "/assets/mascote/002.webp", "/assets/mascote/003.webp", "/assets/mascote/004.webp", "/assets/mascote/005.webp", "/assets/mascote/006.webp", "/assets/mascote/007.webp", "/assets/mascote/008.webp", "/assets/mascote/009.webp", "/assets/mascote/010.webp", "/assets/mascote/011.webp", "/assets/mascote/012.webp", "/assets/mascote/013.webp", "/assets/mascote/014.webp", "/assets/mascote/015.webp", "/assets/mascote/016.webp", "/assets/mascote/017.webp", "/assets/mascote/018.webp", "/assets/mascote/019.webp", "/assets/mascote/020.webp", "/assets/mascote/021.webp", "/assets/mascote/022.webp", "/assets/mascote/023.webp", "/assets/mascote/024.webp", "/assets/mascote/025.webp", "/assets/mascote/026.webp", "/assets/mascote/027.webp", "/assets/mascote/028.webp", "/assets/mascote/029.webp", "/assets/mascote/030.webp", "/assets/mascote/031.webp", "/assets/mascote/032.webp", "/assets/mascote/033.webp", "/assets/mascote/034.webp", "/assets/mascote/035.webp", "/assets/mascote/036.webp", "/assets/mascote/037.webp", "/assets/mascote/038.webp", "/assets/mascote/039.webp", "/assets/mascote/040.webp", "/assets/mascote/041.webp", "/assets/mascote/042.webp", "/assets/mascote/043.webp", "/assets/mascote/044.webp", "/assets/mascote/045.webp", "/assets/mascote/046.webp", "/assets/mascote/047.webp", "/assets/mascote/048.webp", "/assets/mascote/049.webp", "/assets/mascote/050.webp", "/assets/mascote/051.webp", "/assets/mascote/052.webp", "/assets/mascote/053.webp", "/assets/mascote/054.webp", "/assets/mascote/055.webp", "/assets/mascote/056.webp", "/assets/mascote/057.webp", "/assets/mascote/058.webp", "/assets/mascote/059.webp", "/assets/mascote/060.webp", "/assets/mascote/061.webp", "/assets/mascote/062.webp", "/assets/mascote/063.webp", "/assets/mascote/064.webp", "/assets/mascote/065.webp", "/assets/mascote/066.webp", "/assets/mascote/067.webp", "/assets/mascote/068.webp", "/assets/mascote/069.webp", "/assets/mascote/070.webp", "/assets/mascote/071.webp", "/assets/mascote/072.webp", "/assets/mascote/073.webp", "/assets/mascote/074.webp", "/assets/mascote/075.webp", "/assets/mascote/076.webp", "/assets/mascote/077.webp", "/assets/mascote/078.webp", "/assets/mascote/079.webp", "/assets/mascote/080.webp", "/assets/mascote/081.webp", "/assets/mascote/082.webp", "/assets/mascote/083.webp", "/assets/mascote/084.webp", "/assets/mascote/085.webp", "/assets/mascote/086.webp", "/assets/mascote/087.webp", "/assets/mascote/088.webp", "/assets/mascote/089.webp", "/assets/mascote/090.webp", "/assets/mascote/091.webp", "/assets/mascote/092.webp", "/assets/mascote/093.webp", "/assets/mascote/094.webp", "/assets/mascote/095.webp", "/assets/mascote/096.webp", "/assets/mascote/097.webp", "/assets/mascote/098.webp", "/assets/mascote/099.webp", "/assets/mascote/100.webp", "/assets/mascote/101.webp", "/assets/mascote/102.webp", "/assets/mascote/103.webp", "/assets/mascote/104.webp", "/assets/mascote/105.webp", "/assets/mascote/106.webp", "/assets/mascote/107.webp", "/assets/mascote/108.webp", "/assets/mascote/109.webp", "/assets/mascote/110.webp", "/assets/mascote/111.webp", "/assets/mascote/112.webp", "/assets/mascote/113.webp", "/assets/mascote/114.webp", "/assets/mascote/115.webp", "/assets/mascote/116.webp", "/assets/mascote/117.webp", "/assets/mascote/118.webp", "/assets/mascote/119.webp", "/assets/mascote/120.webp", "/assets/mascote/121.webp", "/assets/mascote/122.webp", "/assets/mascote/123.webp", "/assets/mascote/124.webp", "/assets/mascote/125.webp", "/assets/mascote/126.webp", "/assets/mascote/127.webp", "/assets/mascote/128.webp", "/assets/mascote/129.webp", "/assets/mascote/130.webp", "/assets/mascote/131.webp", "/assets/mascote/132.webp", "/assets/mascote/133.webp", "/assets/mascote/134.webp", "/assets/mascote/135.webp", "/assets/mascote/136.webp", "/assets/mascote/137.webp", "/assets/mascote/138.webp", "/assets/mascote/139.webp", "/assets/mascote/140.webp", "/assets/mascote/141.webp", "/assets/mascote/142.webp", "/assets/mascote/143.webp", "/assets/mascote/144.webp", "/assets/mascote/145.webp", "/assets/mascote/146.webp", "/assets/mascote/147.webp", "/assets/mascote/148.webp", "/assets/mascote/149.webp", "/assets/mascote/150.webp", "/assets/mascote/151.webp", "/assets/mascote/152.webp", "/assets/mascote/153.webp", "/assets/mascote/154.webp", "/assets/mascote/155.webp", "/assets/mascote/156.webp", "/assets/mascote/157.webp", "/assets/mascote/158.webp", "/assets/mascote/159.webp"];

 const imgs=[];
 function loadFrame(id){
  if(imgs[id])return imgs[id];
  const img=new Image();
  img.decoding='async';
  imgs[id]=img;
  img.src=sources[id];
  return img;
 }
 const clamp=(v,a=-1,b=1)=>Math.max(a,Math.min(b,v)), ease=t=>{t=clamp(t,0,1);return t*t*(3-2*t)};
 let state='neutral',side='right',start=0,next=5,hover=false,lastHover=-10,target=null,lookSide=1,thinkSide=-1,gx=0,gy=0,last=0;
 let count=0;
 function draw(id,alpha=1,flip=false){
  const frame=loadFrame(id);
  const img=frame.complete&&frame.naturalWidth?frame:imgs[assets.neutral];
  if(!img?.naturalWidth)return;
  ctx.save();ctx.globalAlpha=alpha;
  if(flip){ctx.translate(W,0);ctx.scale(-1,1)}
  ctx.drawImage(img,0,0,W,H);ctx.restore();
 }
 // Blend in premultiplied space so opacity and edges remain stable.
 function renderLayers(layers){ctx.clearRect(0,0,W,H);ctx.globalCompositeOperation='lighter';for(const [id,a,f] of layers)if(a>.001)draw(id,a,f);ctx.globalCompositeOperation='source-over';}
 function sequence(ids,t){return [[ids[Math.round(clamp(t,0,1)*(ids.length-1))],1,false]]}
 function gazeLayers(k,x,y,flip){const ix=Math.round((clamp(x)+1)*3),iy=Math.round((clamp(y)+1)*3);return [[assets[k][iy*7+ix],1,flip]]}
 function getTarget(sign){const r=stage.getBoundingClientRect(),cx=r.left+r.width*.5,cy=r.top+r.height*.39;let best=null,score=Infinity;for(const el of document.querySelectorAll('#perspectiveWorld .equation')){const b=el.getBoundingClientRect(),x=b.left+b.width/2,y=b.top+b.height/2,dx=(x-cx)*sign,dy=cy-y,op=Number(el.getAttribute('opacity')||1);if(dx<r.width*.53||dx>innerWidth*.43||y<50||y>innerHeight*.68||op<.18||b.width<25)continue;const z=Math.abs(dx-r.width*.85)+Math.abs(dy-r.height*.18)*.7;if(z<score){best=el;score=z}}return best}
 function begin(k,t){state=k;start=t;stage.dataset.expression=k;if(k==='look'||k==='thinking'){const sign=k==='look'?lookSide:thinkSide;side=sign>0?'right':'left';if(k==='look')lookSide*=-1;else thinkSide*=-1;target=getTarget(sign);gx=gy=0;}}
 function frame(){if(paused){if(state!=='neutral'){state='neutral';stage.dataset.expression='neutral';}renderLayers([[assets.neutral,1,false]]);return;}const t=sceneClock;if(t-last<.045)return;const dt=Math.min(.12,t-last);last=t;
 if(state==='neutral'&&(hover||t>=next)){const k=hover?'wink':['look','thinking','wink','look','thinking'][count++%5];hover=false;begin(k,t)}
 const p=t-start;
 if(state==='wink'){const duration=.78;if(p>=duration){state='neutral';next=t+5.8;stage.dataset.expression='neutral';renderLayers([[assets.neutral,1,false]]);return;}const a=ease(p/.13)*ease((duration-p)/.18);renderLayers([[a>.48?assets.wink:assets.neutral,1,false]]);return;}
 if(state==='neutral'){renderLayers([[assets.neutral,1,false]]);return;}
 const duration=state==='look'?5.8:5.0, entry=.85,exit=.9,ids=assets[state+'-'+side],flip=side==='left';
 if(p>=duration){state='neutral';stage.dataset.expression='neutral';next=t+5.5;renderLayers([[assets.neutral,1,false]]);return;}
 if(p<entry){renderLayers(sequence(ids,ease(p/entry)));return;}
 if(p>duration-exit){renderLayers(sequence(ids,1-ease((p-duration+exit)/exit)));return;}
 // Follow a visible, genuinely moving equation. Hold the same target while it remains on screen.
 const r=stage.getBoundingClientRect(),cx=r.left+r.width*.5,cy=r.top+r.height*.39,sign=flip?-1:1;
 let tx=0,ty=0;
 if(target){const b=target.getBoundingClientRect(),x=b.left+b.width/2,y=b.top+b.height/2;const opacity=Number(target.getAttribute('opacity')||1);if(x<0||x>innerWidth||y<0||y>innerHeight||opacity<.10){target=getTarget(sign);}else{tx=clamp(((x-cx)*sign/r.width-.85)*1.3);ty=clamp((y-cy)/r.height*2+.35);}}
 if(!target){target=getTarget(sign);tx=.55*Math.sin((p-entry)*.9);ty=-.5+.35*Math.sin((p-entry)*1.1);}
 if(state==='thinking'){tx=.45*tx;ty=.55*ty-.25;}
 const gate=ease((p-entry)/.45)*ease((duration-exit-p)/.85),a=1-Math.exp(-dt*6.0);gx+=(tx*gate-gx)*a;gy+=(ty*gate-gy)*a;
 renderLayers(gazeLayers(state,gx,gy,flip));
 }
 stage.addEventListener('pointerenter',()=>{if(!paused&&state==='neutral'&&sceneClock-lastHover>6){lastHover=sceneClock;hover=true;}});


function active(){return !paused&&!document.hidden;}
let lastPaint=0;
function tick(now){
 animation=null;if(!active())return;
 if(lastTime!==null)sceneClock+=Math.min(.1,(now-lastTime)/1000);lastTime=now;
 if(now-lastPaint>40){paintScene();if(ready&&!app.classList.contains('em-conversa'))frame();lastPaint=now;}
 animation=requestAnimationFrame(tick);
}
function sync(){
 if(!active()){if(animation!==null)cancelAnimationFrame(animation);animation=null;lastTime=null;
 if(ready)renderLayers([[assets.neutral,1,false]]);return;}
 if(animation===null){lastTime=null;animation=requestAnimationFrame(tick);}
}
document.addEventListener('friedman:movimento',event=>{paused=event.detail.pausado;sync();});
document.addEventListener('visibilitychange',sync);
new MutationObserver(sync).observe(app,{attributes:true,attributeFilter:['class']});
loadFrame(assets.neutral).decode().then(()=>{
 ready=true;
 renderLayers([[assets.neutral,1,false]]);
 stage.classList.add('carregado');stage.dataset.expression='neutral';
 if(!paused)sources.forEach((_,id)=>loadFrame(id));
}).catch(()=>{
 // Keep the static mascot if its animated canvas cannot be initialized.
});
paintScene();
sync();
})();
