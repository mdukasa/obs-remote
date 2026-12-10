// OBS Remote: the Switcher tab: scene keys, TAKE, Auto switch; Go live and Record in the header.
// One of the app's scripts, loaded in order by index.html; they share one global scope (see docs/HOW-IT-WORKS.md).
"use strict";
/* ---------- scenes ---------- */
async function loadScenes(){
  const [list,studio,coll]=await Promise.all([obs.call("GetSceneList"),obs.call("GetStudioModeEnabled"),obs.call("GetSceneCollectionList").catch(()=>({}))]);
  S.scenes=list.scenes.slice().sort((a,b)=>b.sceneIndex-a.sceneIndex).map(s=>s.sceneName);
  S.program=list.currentProgramSceneName;S.studio=studio.studioModeEnabled;S.preview=S.studio?list.currentPreviewSceneName:"";
  S.collection=coll.currentSceneCollectionName||"";$("title").textContent=S.collection||"OBS";
  await loadFavs();
  renderScenes();refreshLiveSources();renderPageIfOpen();
  if(shown("tabLive"))loadSceneThumbs();
}
const visibleScenes=()=>{const f=S.fav.size?S.scenes.filter(n=>S.fav.has(n)):[];
  // no favourites: every scene is a key. Favourites: those, plus whatever is on air or in preview.
  return f.length?S.scenes.filter(n=>S.fav.has(n)||n===S.program||n===S.preview):S.scenes};
function renderScenes(){
  const vis=visibleScenes(),starred=vis.length<S.scenes.length||S.scenes.some(n=>S.fav.has(n));
  $("scenes").innerHTML=vis.map(n=>{const c=n===S.program?"pgm":n===S.preview?"pvw":"";
    return `<button class="key ${c}" data-scene="${esc(n)}"><span class="th"><img data-th="${esc(n)}" alt=""${S.sthumbs[n]?` src="${S.sthumbs[n]}"`:""}></span><span class="kn">${esc(n)}</span>${c?`<span class="tally">${c==="pgm"?"PGM":"PVW"}</span>`:""}</button>`}).join("")
    +(starred?`<button class="key all" data-all><span class="th">${S.scenes.length}</span><span class="kn">All scenes</span></button>`:"");
  if(!S.scenes.length)$("scenes").innerHTML=`<div class="empty">${obs.ready?"No scenes in this collection.":"Not connected to OBS."}</div>`;
  const nf=S.scenes.filter(n=>S.fav.has(n)).length;
  $("btnFav").innerHTML=(nf?ICON.starOn:ICON.star)+(nf?`${nf} favourites`:"Pick favourites");
  $("btnFav").hidden=S.scenes.length<2;
  $("monitors").classList.toggle("single",!S.studio);$("monPvw").hidden=!S.studio;
  $("btnTake").hidden=!S.studio;layoutTake();
  $("namePgm").textContent=S.program;$("namePvw").textContent=S.preview;
  $("sceneHint").textContent=typeof FINE!=="undefined"&&FINE.matches  // a mouse: keys.js adds double-click and right-click
    ?(S.studio?"· click to preview, double-click to take, right-click to project":"· click to go live, right-click to project")
    :(S.studio?"· tap to preview":"· tap to go live")+", hold to project";
}
function useScene(n){buzz();
  if(S.studio)obs.call("SetCurrentPreviewScene",{sceneName:n}).catch(fail);
  else obs.call("SetCurrentProgramScene",{sceneName:n}).catch(fail);
  setTimeout(()=>sceneThumb(n),700)}  // refresh its key once it has switched
$("scenes").addEventListener("click",e=>{
  if(e.target.closest("[data-all]"))return openScenes();
  const b=e.target.closest("[data-scene]");if(!b)return;useScene(b.dataset.scene)});
$("btnFav").onclick=()=>openScenes();
/* Hold a scene key: open an OBS projector of that scene on one of the OBS PC's screens (OBS's own right-click >
   Fullscreen Projector). obs-websocket can open projectors but not close them, so the sheet says how to close one
   at the PC, and the screen at 0,0 (normally the one OBS itself is on) asks first. */
(()=>{
  const P=$("scenes");let t=null,fired=false,xy=null,key=null;
  const cancel=()=>{clearTimeout(t);t=null;key?.classList.remove("holding");key=null};
  P.addEventListener("pointerdown",e=>{const b=e.target.closest("[data-scene]");if(!b||e.button>0)return;
    fired=false;xy=[e.clientX,e.clientY];key=b;b.classList.add("holding");
    t=setTimeout(()=>{const n=b.dataset.scene;cancel();fired=true;buzz(40);projectorSheet(n)},650)});
  P.addEventListener("pointermove",e=>{if(t&&xy&&Math.hypot(e.clientX-xy[0],e.clientY-xy[1])>12)cancel()});
  ["pointerup","pointercancel","pointerleave"].forEach(ev=>P.addEventListener(ev,()=>{if(t)cancel()}));
  P.addEventListener("contextmenu",e=>{if(e.target.closest("[data-scene]"))e.preventDefault()});
  // the click that ends a hold mustn't also switch to the scene
  P.addEventListener("click",e=>{if(fired){fired=false;e.stopImmediatePropagation()}},true);
})();
const scrName=m=>{const n=(m.monitorName||"").trim();
  return !n||/^\\\\\.\\/.test(n)?`Screen ${m.monitorIndex+1}`:n.replace(/\(\d+\)$/,"").trim()};
const scrMain=m=>m.monitorPositionX===0&&m.monitorPositionY===0;
async function projectorSheet(scene){
  if(!obs.ready)return toast("Not connected to OBS",true);
  let mons;try{mons=(await obs.call("GetMonitorList")).monitors||[]}catch(e){return fail(e)}
  mons.sort((a,b)=>a.monitorPositionY-b.monitorPositionY||a.monitorPositionX-b.monitorPositionX);
  sheet(`<h3>Show “${esc(scene)}” on a screen</h3>
    <p>Opens an OBS projector of this scene on the OBS PC. To close it, press Esc on it at the PC (or right-click › Close).</p>
    <div class="list">${mons.map((m,i)=>`<button class="row prow" data-pmon="${m.monitorIndex}"><span class="scr">${i+1}</span><span class="grow">${esc(scrName(m))}${scrMain(m)?'<span class="tagm">Main</span>':""}<small>Fullscreen · ${m.monitorWidth}×${m.monitorHeight}</small></span></button>`).join("")}
      <button class="row prow" data-pmon="-1"><span class="scr">${ICON.monitor}</span><span class="grow">In a window<small>A projector window on the PC's desktop</small></span></button></div>
    <div class="btns one"><button data-close>Cancel</button></div>`,
  close=>$("sheet").querySelectorAll("[data-pmon]").forEach(b=>b.onclick=()=>{buzz();close();
    const idx=+b.dataset.pmon,m=mons.find(x=>x.monitorIndex===idx),where=m?scrName(m):"a window";
    const go=()=>obs.call("OpenSourceProjector",{sourceName:scene,monitorIndex:idx})
      .then(()=>toast(`Showing ${scene} on ${where}`)).catch(fail);
    if(m&&scrMain(m))confirmSheet(`Cover ${where}?`,`This is the PC's main screen, normally where OBS is. A fullscreen projector covers it until someone at the PC presses Esc.`,"Show it",true,go);
    else go()}))}
/* Favourites live in OBS (obs-websocket persistent data), per scene collection, so every phone shows the same keys. */
const FAVS={realm:"OBS_WEBSOCKET_DATA_REALM_PROFILE",slotName:"obs-remote.favourites"};
async function loadFavs(){
  const r=await obs.call("GetPersistentData",FAVS).catch(()=>null);
  S.favAll=r?.slotValue&&typeof r.slotValue==="object"?r.slotValue:{};
  S.fav=new Set(S.favAll[S.collection]||[])}
function saveFavs(){S.favAll={...(S.favAll||{}),[S.collection]:S.scenes.filter(n=>S.fav.has(n))};
  return obs.call("SetPersistentData",{...FAVS,slotValue:S.favAll}).catch(fail)}
/* Scene thumbnails: small screenshots, taken while the Switcher is open and when a scene is tapped. Program and
   preview keys follow the monitor pictures instead, which are fetched anyway. */
function setThumb(n,url){S.sthumbs[n]=url;document.querySelectorAll(`img[data-th="${CSS.escape(n)}"]`).forEach(i=>{if(i.src!==url)i.src=url})}
async function sceneThumb(n){if(!obs.ready)return;
  try{const r=await obs.call("GetSourceScreenshot",{sourceName:n,imageFormat:"jpg",imageWidth:192,imageCompressionQuality:50});setThumb(n,r.imageData)}catch{}}
let thumbsBusy=false;
async function loadSceneThumbs(){if(thumbsBusy||!obs.ready)return;thumbsBusy=true;
  try{for(const n of visibleScenes()){if(!shown("tabLive")||document.hidden)break;if(n!==S.program&&n!==S.preview)await sceneThumb(n)}}
  finally{thumbsBusy=false}}
// TAKE = studio-mode transition using OBS's selected transition (e.g. Fade 300 ms), shown on the button
S.trans={name:"",duration:0};
async function loadTransitions(){
  const [cur,list]=await Promise.all([obs.call("GetCurrentSceneTransition"),obs.call("GetSceneTransitionList").catch(()=>({transitions:[]}))]);
  S.trans={name:cur.transitionName,duration:cur.transitionDuration||0};
  renderTake();
}
function renderTake(){
  const t=S.trans,fixed=/cut/i.test(t.name||"");
  $("btnTake").innerHTML=`TAKE${ICON.take}<small>${esc(t.name||"")}${!fixed&&t.duration?` · ${t.duration} ms`:""}</small>`;
}
$("btnTake").onclick=()=>{buzz(25);obs.call("TriggerStudioModeTransition").catch(fail)};
obs.on("CurrentSceneTransitionChanged",()=>loadTransitions().catch(()=>{}));
obs.on("CurrentSceneTransitionDurationChanged",d=>{S.trans.duration=d.transitionDuration;renderTake()});
obs.on("CurrentProgramSceneChanged",d=>{S.program=d.sceneName;renderScenes();refreshLiveSources()});
obs.on("CurrentPreviewSceneChanged",d=>{S.preview=d.sceneName;renderScenes()});
obs.on("StudioModeStateChanged",()=>loadScenes().catch(fail));
["SceneCreated","SceneRemoved","SceneNameChanged","SceneListChanged"].forEach(ev=>obs.on(ev,()=>loadScenes().catch(fail)));

// which sources are visible in the program (one level of nested scenes/groups) -> ON AIR warning, live-only audio
async function refreshLiveSources(){
  const live=new Set(),seen=new Set();
  async function walk(scene,depth){
    if(seen.has(scene)||depth>3)return;seen.add(scene);
    let items;try{items=(await obs.call("GetSceneItemList",{sceneName:scene})).sceneItems}catch{return}
    for(const it of items){if(!it.sceneItemEnabled)continue;live.add(it.sourceName);
      if(it.isGroup)await walkGroup(it.sourceName,depth+1);else if(it.sourceType==="OBS_SOURCE_TYPE_SCENE")await walk(it.sourceName,depth+1)}}
  async function walkGroup(g,depth){let items;try{items=(await obs.call("GetGroupSceneItemList",{sceneName:g})).sceneItems}catch{return}
    for(const it of items)if(it.sceneItemEnabled){live.add(it.sourceName);if(it.sourceType==="OBS_SOURCE_TYPE_SCENE")await walk(it.sourceName,depth+1)}}
  if(S.program)await walk(S.program,0);S.liveSources=live;renderCams();
}
obs.on("SceneItemEnableStateChanged",d=>{if(d.sceneName===S.program||S.liveSources.has(d.sceneName))refreshLiveSources()});

/* ---------- stream and recording ----------
   Status lives in the header tags. Tapping either opens a sheet: starting asks first (YouTube questions where
   OBS needs them); stopping is a one-second hold, so a stray tap can't end the service. */
async function loadOutputs(withStats){
  const t0=performance.now();
  const [st,rc,stats]=await Promise.all([obs.call("GetStreamStatus"),obs.call("GetRecordStatus"),withStats?obs.call("GetStats"):null]);
  const at=(t0+performance.now())/2;  // OBS read its durations about halfway through the round trip
  S.stream=st;S.rec=rc;if(stats)S.stats=stats;clockFrom(st,"stream",at);clockFrom(rc,"rec",at);renderOutputs();
}
/* Timecodes: OBS's outputTimecode is a whole second, read once a second and late by the network trip, so it trailed
   OBS's own counter by 1-2 s. Instead each poll gives outputDuration (ms) and when it was read; between polls the
   phone's clock carries it on, and the display ticks four times a second. Paused or reconnecting: it holds. A second
   already shown is never taken back by a slightly lower reading (that would look like the clock stepping back). */
const clk={stream:null,rec:null};
function clockFrom(st,key,at){
  if(!st.outputActive||typeof st.outputDuration!=="number"){clk[key]=null;return}
  clk[key]={base:st.outputDuration,at,run:!st.outputPaused&&!st.outputReconnecting,shown:clk[key]?.shown??-1}}
function clockTc(key,fallback){const c=clk[key];if(!c)return tc(fallback);
  let s=Math.floor((c.base+(c.run?performance.now()-c.at:0))/1000);
  if(s<c.shown&&c.shown-s<=1)s=c.shown;c.shown=s;
  const p=n=>String(n).padStart(2,"0");return `${p(Math.floor(s/3600))}:${p(Math.floor(s/60)%60)}:${p(s%60)}`}
setInterval(()=>{if((clk.stream||clk.rec)&&!document.hidden)renderOutputs()},250);
function statsParts(){const st=S.stats;if(!st)return null;const s=S.stream.outputActive;
  const dropped=s?S.stream.outputSkippedFrames:0,tot=s?S.stream.outputTotalFrames:0;
  // warnings, each as [label, value]: frames OBS's renderer couldn't draw in time (since OBS started),
  // and network congestion while streaming
  const x=[];if(st.renderSkippedFrames)x.push(["Frames skipped in rendering",String(st.renderSkippedFrames)]);
  if(s&&S.stream.outputCongestion>0.1)x.push(["Network congestion",(S.stream.outputCongestion*100).toFixed(0)+"%"]);
  return{cpu:st.cpuUsage.toFixed(0)+"%",fps:st.activeFps.toFixed(1),dropped:s?`${dropped}${tot?` (${(100*dropped/tot).toFixed(1)}%)`:""}`:"–",extra:x}}
function renderOutputs(){
  // not connected: no Go live / Record to offer (they'd only fail); the Start OBS banner says what's wrong
  $("tagStream").hidden=$("tagRec").hidden=!obs.ready;
  const s=!!S.stream.outputActive,r=!!S.rec.outputActive,rp=S.rec.outputPaused,rc=S.stream.outputReconnecting;
  $("tagStream").className="tag "+(s?(rc?"warn":"on"):"act");
  const sT=clockTc("stream",S.stream.outputTimecode),rT=clockTc("rec",S.rec.outputTimecode);
  $("tagStreamT").innerHTML=s?(rc?"Reconnecting":`<span class="lw">LIVE </span>${sT}`):"Go live";
  $("tagStream").ariaLabel=s?(rc?"Stream reconnecting: stream and recording controls":"Live: stream and recording controls"):"Go live";
  $("tagRec").className="tag "+(r?"on":"act");
  $("tagRecT").innerHTML=r?`<span class="lw">${rp?"PAUSED":"REC"} </span>${rT}`:"Record";
  $("tagRec").ariaLabel=r?"Recording: stream and recording controls":"Record";
  // the sheet, if it's open
  if($("oStream")){
    $("oStream").innerHTML=s?(rc?`<span class="warn">Reconnecting…</span>`:`<span class="live">Live</span> · ${sT}`):"Not streaming";
    $("oRec").innerHTML=r?`<span class="live">${rp?"Paused":"Recording"}</span> · ${rT}`:"Not recording";
    setHold($("hStream"),s,"Go live");setHold($("hRec"),r,"Record")}
  renderMenuStats();
}
function setHold(b,on,startLabel){if(!b||b.dataset.holding)return;b.classList.toggle("go",!on);b.querySelector("span").textContent=on?"Hold to stop":startLabel}
function openOutputs(){
  sheet(`<h3>Stream and recording</h3><p>Starting asks first. Stopping needs a press and hold, so a stray tap can't end it.</p>
    <div class="out"><div class="oname">${ICON.broadcast}<div><b>Stream</b><span id="oStream"></span></div></div><button class="hold" id="hStream"><i class="fill"></i><span></span></button></div>
    <div class="out"><div class="oname">${ICON.rec}<div><b>Recording</b><span id="oRec"></span></div></div><button class="hold" id="hRec"><i class="fill"></i><span></span></button></div>
    <div class="btns one"><button data-close>Done</button></div>`,()=>{
    renderOutputs();
    holdToStop($("hStream"),()=>S.stream.outputActive,startStream,
      ()=>obs.call("StopStream").then(()=>toast("Stream stopping")).catch(fail));
    holdToStop($("hRec"),()=>S.rec.outputActive,
      ()=>confirmSheet("Start recording?","Records to the OBS PC's recording folder.","Record",false,()=>obs.call("StartRecord").catch(fail)),
      ()=>obs.call("StopRecord").then(r=>toast("Saved: "+(r.outputPath||"").split(/[\\/]/).pop())).catch(fail))})}
$("tagStream").onclick=$("tagRec").onclick=()=>{buzz();openOutputs()};
// Off: a tap starts (after asking). On: hold one second to stop; letting go early does nothing.
function holdToStop(b,isOn,start,stop){let raf=0,t0=0;const fill=b.querySelector(".fill");
  const reset=()=>{cancelAnimationFrame(raf);raf=0;fill.style.transform="scaleX(0)";delete b.dataset.holding;renderOutputs()};
  b.addEventListener("click",()=>{if(!isOn())start()});
  b.addEventListener("pointerdown",e=>{if(!isOn())return;try{b.setPointerCapture(e.pointerId)}catch{}b.dataset.holding=1;t0=performance.now();
    b.querySelector("span").textContent="Keep holding…";
    const step=now=>{const p=Math.min(1,(now-t0)/1000);fill.style.transform=`scaleX(${p})`;
      if(p<1)raf=requestAnimationFrame(step);else{buzz(40);reset();stop()}};raf=requestAnimationFrame(step)});
  ["pointerup","pointercancel","lostpointercapture"].forEach(ev=>b.addEventListener(ev,()=>{if(raf)reset()}));
  b.addEventListener("contextmenu",e=>e.preventDefault())}
async function startStream(){
  const yt=await ytAccount();
  // a broadcast already set up in OBS (Manage Broadcast on the PC): OBS streams to it, no questions
  const ready=yt&&await fetch("/api/youtube",{cache:"no-store"}).then(r=>r.ok?r.json():{}).then(j=>j.ready).catch(()=>false);
  if(ready)return confirmSheet("Start the stream?","OBS will go live to the YouTube broadcast already set up in OBS.","Go live",true,()=>obs.call("StartStream").then(()=>toast("Stream starting")).catch(fail));
  if(yt)return ytSheet(yt);
  confirmSheet("Start the stream?","OBS will go live to the configured service.","Go live",true,()=>obs.call("StartStream").then(()=>toast("Stream starting")).catch(fail))}
