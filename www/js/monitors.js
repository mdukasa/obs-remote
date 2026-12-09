// OBS Remote: the preview, program and camera pictures.
// One of the app's scripts, loaded in order by index.html; they share one global scope (see docs/HOW-IT-WORKS.md).
"use strict";
/* ---------- monitors (OBS-rendered frames) ----------
   A GetSourceScreenshot costs OBS ~8 ms and doesn't disturb its render loop (measured), so we pull
   frames back-to-back up to the Picture setting's rate. Only one request per monitor is in flight, so a
   slow Wi-Fi link just lowers the frame rate instead of piling up. Each frame is decoded off-screen
   before it is swapped in, so there is no flicker. */
const FPS={smooth:25,balanced:10,saver:2};
const shotErr={},fpsCount={},keyAt={};
async function frame(src,imgId,w,q,still){
  if(!src||(shotErr[src]&&performance.now()-shotErr[src]<1500))return; // e.g. camera offline: retry slowly
  let r;try{r=await obs.call("GetSourceScreenshot",{sourceName:src,imageFormat:"jpg",imageWidth:w,imageCompressionQuality:q})}
  catch{shotErr[src]=performance.now();return}
  delete shotErr[src];
  // decode() can stall (e.g. a backgrounded tab); never let it hold up the picture loop for more than 2 s
  const im=new Image();im.src=r.imageData;
  try{await Promise.race([im.decode(),sleep(2000).then(()=>{throw new Error("decode timeout")})])}catch{return}
  // the user may have switched camera while this frame was on its way: don't show the old camera
  if(still&&!still())return;
  const old=$(imgId);if(!old)return;im.id=imgId;im.alt="";old.replaceWith(im);
  fpsCount[imgId]=(fpsCount[imgId]||0)+1;
  // program and preview keys follow the monitors (at most twice a second)
  if(imgId!=="imgCam"&&performance.now()-(keyAt[imgId]||0)>500){keyAt[imgId]=performance.now();setThumb(src,r.imageData)}
}
async function shotLoop(){
  for(;;){
    if(!obs.ready||document.hidden||(S.tab!=="tabLive"&&S.tab!=="tabCam")){await sleep(300);continue}
    const t0=performance.now();
    if(S.tab==="tabLive")await Promise.all([frame(S.program,"imgPgm",480,55),S.studio&&frame(S.preview,"imgPvw",480,55)]);
    else{const d=curDev();if(d){const src=picOf(d);await frame(src,"imgCam",640,62,()=>S.tab==="tabCam"&&picOf(curDev())===src)}else await sleep(300)}
    const wait=1000/(FPS[S.quality]||25)-(performance.now()-t0);
    await sleep(Math.max(wait,4));
  }
}
setInterval(()=>{ // small fps readout on each monitor
  for(const id of ["imgPgm","imgPvw","imgCam"]){const el=$(id+"Fps");if(el)el.textContent=fpsCount[id]?fpsCount[id]+" fps":"";fpsCount[id]=0}},1000);
