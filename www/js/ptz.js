// OBS Remote: the Camera tab: PTZ moves, presets, focus, refresh camera.
// One of the app's scripts, loaded in order by index.html; they share one global scope (see docs/HOW-IT-WORKS.md).
"use strict";
/* ---------- PTZ ---------- */
const curDev=()=>S.devices.find(d=>d.device===S.dev);
async function loadDevices(){
  // obs-ptz only has a websocket API from v0.20.0-pre5 / the 1.0 betas. The stable 0.19.x has none, so OBS answers
  // "vendor not found" (code 600) and the Camera tab can't work; say so instead of "no cameras".
  S.ptzMissing=false;
  const r=await obs.call("CallVendorRequest",{vendorName:"obs-ptz",requestType:"ptz_list_devices",requestData:{}})
    .catch(e=>{S.ptzMissing=e.code===600||/vendor/i.test(e.message);return null});
  const devs=r?.responseData?.devices||[];
  S.videoInputs=((await obs.call("GetInputList").catch(()=>({inputs:[]}))).inputs||[])
    .filter(i=>i.inputKindCaps===undefined||(i.inputKindCaps&1)).map(i=>i.inputName);
  S.camCfg=await loadCamCfg();
  S.devices=await Promise.all(devs.map(async d=>{
    const [st,caps]=await Promise.all([obs.ptz(d.device,"ptz_get_state").catch(()=>({state:{}})),loadCaps(d.source)]);
    return{device:d.device,source:d.source,kind:d.name,state:st.state||{},caps,auto:await autoPicture(d.source)}}));
  S.devices.sort((a,b)=>nameOf(a).localeCompare(nameOf(b),undefined,{numeric:true,sensitivity:"base"}));
  if(!curDev()&&S.devices.length)S.dev=(S.devices.find(d=>d.state.connected)||S.devices[0]).device;
  renderCams();await loadPresets();
}
// obs-ptz clamps every move to the camera's own max speed (PTZ filter → Speed settings), it doesn't scale.
// e.g. a camera capped at 0.15 would hit the cap at ~15% on a raw 0..1 slider, and the rest of the slider would do nothing.
// Read the caps and scale into them instead: the slider now runs from slow to that camera's max.
async function loadCaps(source){
  const r=await obs.call("GetSourceFilterList",{sourceName:source}).catch(()=>null);
  const f=(r?.filters||[]).find(x=>/^ca\.secretlab\.obs-ptz\./.test(x.filterKind));
  const st=f?.filterSettings||{},n=(k,alt)=>{const v=st[k]??st[alt];return v>0?v:1};
  return{pan:n("pan_speed_max","pantilt_speed_max"),tilt:n("tilt_speed_max","pantilt_speed_max"),zoom:n("zoom_speed_max"),focus:n("focus_speed_max")};
}
const capOf=k=>curDev()?.caps?.[k]??1;
// The PTZ control can sit on a different source from the picture, e.g. VISCA on a hidden webcam source "CAM01"
// while the scene shows "CAM01-NDI". If the PTZ source isn't producing video, use an active source whose name
// starts with the same name.
async function autoPicture(source){
  const active=n=>obs.call("GetSourceActive",{sourceName:n}).then(r=>r.videoActive||r.videoShowing).catch(()=>false);
  if(await active(source))return source;
  const low=source.toLowerCase();
  for(const n of (S.videoInputs||[]).filter(n=>n!==source&&n.toLowerCase().startsWith(low)))if(await active(n))return n;
  return source;
}
// Names and picture sources saved in OBS by earlier versions (Settings → Cameras) are still honoured, so a camera
// set up that way keeps working. The app no longer edits them: cameras otherwise show their OBS source names.
const CAMCFG={realm:"OBS_WEBSOCKET_DATA_REALM_PROFILE",slotName:"obs-remote.cameras"};
async function loadCamCfg(){
  const r=await obs.call("GetPersistentData",CAMCFG).catch(()=>null);const v=r?.slotValue;
  return{names:v?.names||{},pictures:v?.pictures||{}};
}
const nameOf=d=>d?(S.camCfg?.names?.[d.source]||d.source):"";
const picOf=d=>d?(S.camCfg?.pictures?.[d.source]||d.auto||d.source):"";
const isLive=d=>!!d&&(S.liveSources.has(d.source)||S.liveSources.has(picOf(d)));
function renderCams(){
  $("camList").innerHTML=S.devices.length?S.devices.map(d=>`<button class="chip${d.device===S.dev?" sel":""}" data-dev="${d.device}"><span class="dot ${d.state.connected?"ok":""}"></span>${esc(nameOf(d))}${isLive(d)?'<span class="air">ON AIR</span>':""}</button>`).join("")
    :S.ptzMissing?`<div class="empty">OBS has no PTZ control for this app. It needs obs-ptz <b>1.0 (beta)</b> or newer with Settings → Websocket access = “Control”. The stable 0.19.x release has no websocket control. Everything on the Switcher still works.</div>`
    :`<div class="empty">${obs.ready?"No PTZ cameras found. Is the obs-ptz plugin loaded, with websocket access set to “Control”?":"Not connected to OBS."}</div>`;
  const d=curDev();
  $("onair").classList.toggle("show",isLive(d));
  $("camMon").classList.toggle("pgm",isLive(d));
  if(d){const f=d.state.features||{};
    const pn=picOf(d)!==d.source?` (picture: ${picOf(d)})`:"";
    $("camState").textContent=(d.state.connected?`${nameOf(d)} · ${d.kind.replace(" PTZ Control","")}`:`${nameOf(d)} · camera not connected`)+pn;
    $("focusRow").hidden=!f.focus;
    $("afL").textContent=f.autofocus?(d.state.focus_af_enabled===false?"Manual focus":"Auto focus"):"Auto focus";
    $("btnAF").classList.toggle("on",!!f.autofocus&&d.state.focus_af_enabled!==false);
    $("btnAF").title=$("btnAF").ariaLabel=f.autofocus?(d.state.focus_af_enabled===false?"Auto focus is off: tap to turn it on":"Auto focus is on: tap to turn it off"):"Auto focus";
    $("btnAF").disabled=!f.autofocus;
    document.querySelectorAll("[data-zoom]").forEach(b=>b.disabled=!f.zoom);
  }else $("camState").textContent="";
  $("camPrev").hidden=$("camNext").hidden=S.devices.length<2;
  camInd();
  renderAudio();camFade();if(shown("tabCam"))camNudge();
  if(!$("menu").hidden)renderMenu();
}
// Highlight behind the selected chip. renderCams() rebuilds the chips, so start it where it was and let it slide.
// One highlight element for the life of the page (only the chip list is rebuilt), so a slide in progress
// carries on even when a camera's state update re-renders the chips mid-way.
function camInd(jump){const c=$("cams"),ind=c.querySelector(".ind"),list=$("camList"),sel=list.querySelector(".chip.sel");
  if(!sel){ind.hidden=true;return}
  if(!sel.offsetWidth)return;  // tab hidden: placed when it's shown
  // the dark copy of the row, lined up with the real one (no ids, no data-dev: it's only paint)
  const t=ind.firstElementChild;t.innerHTML=list.innerHTML;t.querySelectorAll(".chip").forEach(x=>{x.classList.remove("sel");x.removeAttribute("data-dev");x.tabIndex=-1});
  t.style.left=list.offsetLeft+"px";t.style.top=list.offsetTop+"px";
  jump=jump||ind.hidden;ind.hidden=false;
  ind.classList.toggle("drag",!!jump);   // first showing / resize: place it without sliding
  placeInd(sel.offsetLeft,sel.offsetTop,sel.offsetWidth,sel.offsetHeight);
  if(jump){ind.offsetWidth;ind.classList.remove("drag")}}
// transform + width only (no left/top), so the browser can slide it smoothly; the dark copy moves the other way
function placeInd(x,y,w,h){const ind=$("cams").querySelector(".ind");
  ind.style.transform=`translate(${x}px,${y}px)`;ind.style.width=w+"px";ind.style.height=h+"px";
  ind.firstElementChild.style.transform=`translate(${-x}px,${-y}px)`}
// During a swipe on the picture the highlight follows the finger part of the way toward the camera it will switch to
// (frac 0..1); letting go finishes the slide (or springs back) with the usual easing.
function camIndToward(dev,frac){const c=$("cams"),ind=c.querySelector(".ind"),list=$("camList"),a=list.querySelector(".chip.sel"),
  b=dev&&list.querySelector(`.chip[data-dev="${CSS.escape(dev)}"]`);
  if(!a||ind.hidden)return;if(!b||!frac){if(ind.classList.contains("drag"))camInd();return}
  ind.classList.add("drag");const l=(p,q)=>p+(q-p)*frac;
  placeInd(l(a.offsetLeft,b.offsetLeft),l(a.offsetTop,b.offsetTop),l(a.offsetWidth,b.offsetWidth),a.offsetHeight)}
addEventListener("resize",()=>camInd(true));
// Camera chips: fade the side(s) that have more cameras, and nudge the row once so a swipe looks possible.
function camFade(){const c=$("cams"),max=c.scrollWidth-c.clientWidth;
  c.style.setProperty("--fl",c.scrollLeft>2?"36px":"0px");c.style.setProperty("--fr",c.scrollLeft<max-2?"36px":"0px")}
$("cams").addEventListener("scroll",camFade,{passive:true});addEventListener("resize",camFade);
let camNudged=false;
function camNudge(){const c=$("cams");if(camNudged||c.scrollWidth-c.clientWidth<8||c.scrollLeft>2)return;camNudged=true;
  setTimeout(()=>{c.scrollBy({left:48,behavior:"smooth"});setTimeout(()=>c.scrollBy({left:-48,behavior:"smooth"}),450)},350)}
// Arrows: clear at first, then faded back after 3 s untouched, so they don't sit over the picture.
let wakeT;function camWake(){const m=$("camView");m.classList.remove("idle");clearTimeout(wakeT);wakeT=setTimeout(()=>m.classList.add("idle"),3000)}
$("camView").addEventListener("pointerdown",camWake);
function selectCam(dev){
  if(!dev||dev===S.dev)return;
  stopMove();S.dev=dev;store.set("dev",S.dev);$("imgCam").removeAttribute("src");renderCams();loadPresets();
  $("camList").querySelector(".chip.sel")?.scrollIntoView({block:"nearest",inline:"nearest",behavior:"smooth"});
}
$("camList").addEventListener("click",e=>{const b=e.target.closest("[data-dev]");if(b)selectCam(b.dataset.dev)});
// Swipe the camera picture left/right for the next/previous camera (wraps round). Pointer events, so it
// works with a finger, pen or mouse. Only a mostly sideways move counts; up/down still scrolls the page
// (touch-action:pan-y hands vertical moves to the browser, which then cancels the pointer). Never moves a camera.
// The picture follows the finger; the name of the camera it will switch to peeks in from the side. Let go past
// a quarter of the width (or flick) to switch, otherwise it springs back. Only transform/opacity change, once
// per frame, so the browser does it on the GPU without re-layout.
(()=>{
  const mon=$("camMon"),peek=$("camPeek");let sx=0,sy=0,id=null,drag=false,dx=0,raf=0,vx=0,lx=0,lt=0,busy=false;
  $("imgCam").draggable=false;
  const target=dir=>{const n=S.devices.length,i=Math.max(0,S.devices.findIndex(d=>d.device===S.dev));return S.devices[(i+dir+n)%n]};
  const paint=()=>{raf=0;const w=mon.offsetWidth||1,x=S.devices.length<2?dx*.25:dx;  // one camera: rubber band
    mon.style.transform=`translateX(${x}px)`;mon.style.opacity=String(1-Math.min(.5,Math.abs(x)/w*.6));
    const t=S.devices.length>1&&Math.abs(x)>12?target(x<0?1:-1):null;
    peek.textContent=t?nameOf(t):"";peek.className="peek "+(x<0?"r":"l");
    peek.style.opacity=t?String(Math.min(1,Math.abs(x)/(w*.25))):"0";
    camIndToward(t?.device,t?Math.min(1,Math.abs(x)/w):0)};  // the name pill follows the picture
  // (the race with a timer: a backgrounded page may never finish the animation)
  const settle=async(to,ms)=>{const from=mon.style.transform||"none",fo=mon.style.opacity||"1";
    const a=mon.animate([{transform:from,opacity:fo},{transform:to,opacity:to==="none"?1:.4}],{duration:ms,easing:"cubic-bezier(.2,.8,.2,1)"});
    mon.style.transform=to==="none"?"":to;mon.style.opacity=to==="none"?"":".4";try{await Promise.race([a.finished,sleep(ms+80)])}catch{}};
  const end=async()=>{id=null;if(!drag)return;drag=false;if(raf){cancelAnimationFrame(raf);raf=0}
    peek.style.opacity="0";const w=mon.offsetWidth||1,fast=Math.abs(vx)>.5&&Math.sign(vx)===Math.sign(dx);
    if(S.devices.length<2||(Math.abs(dx)<w*.25&&!fast)){camInd();await settle("none",220);return}  // pill springs back too
    await go(dx<0?1:-1)};
  const go=async dir=>{if(busy||S.devices.length<2)return;busy=true;const w=mon.offsetWidth||1;
    await settle(`translateX(${-dir*w}px)`,140);              // old camera slides out...
    selectCam(target(dir).device);
    mon.style.transform=`translateX(${dir*w*.35}px)`;mon.style.opacity=".4";
    await settle("none",240);busy=false};                     // ...new one slides in from the other side
  $("camPrev").onclick=()=>{buzz();go(-1);camWake()};$("camNext").onclick=()=>{buzz();go(1);camWake()};
  // A swipe can start anywhere on the picture, arrows included. The pointer is only captured once the move is a
  // sideways drag, so a plain tap on an arrow stays an ordinary click.
  mon.parentElement.addEventListener("pointerdown",e=>{if(!e.isPrimary||e.button>0||busy)return;
    id=e.pointerId;sx=lx=e.clientX;sy=e.clientY;lt=e.timeStamp;dx=0;vx=0;drag=false});
  mon.parentElement.addEventListener("pointermove",e=>{if(e.pointerId!==id)return;const mx=e.clientX-sx,my=e.clientY-sy;
    if(!drag){if(Math.abs(mx)>8&&Math.abs(mx)>Math.abs(my)){drag=true;try{mon.parentElement.setPointerCapture(id)}catch{}}else{if(Math.abs(my)>10)id=null;return}}
    // flick speed: skip samples that arrive within 8 ms of the last (batched touch events would read as a huge flick)
    const dt=e.timeStamp-lt;if(dt>=8){vx=.7*vx+.3*((e.clientX-lx)/dt);lx=e.clientX;lt=e.timeStamp}
    dx=mx;if(!raf)raf=requestAnimationFrame(paint)});
  mon.parentElement.addEventListener("pointerup",e=>{if(e.pointerId===id)end()});
  mon.parentElement.addEventListener("pointercancel",e=>{if(e.pointerId===id){dx=0;if(raf){cancelAnimationFrame(raf);raf=0}camInd();end()}});
})();
obs.on("VendorEvent",d=>{
  if(d.vendorName!=="obs-ptz")return;const ed=d.eventData||{};
  if(d.eventType==="ptz_state_changed"){const dev=S.devices.find(x=>x.device===ed.device||x.source===ed.source);
    if(dev){Object.assign(dev.state,ed.changed||{});renderCams()}}
  else if(/^ptz_preset_/.test(d.eventType)&&(!ed.device||ed.device===S.dev)&&d.eventType!=="ptz_preset_recalled")loadPresets();
});
// Move | Presets: two faces of one panel; the phone remembers the last one. On a computer-sized screen there's room
// for both side by side (like obs-ptz's own dock), so neither is hidden.
function applyFace(){document.querySelectorAll(".pseg [data-face]").forEach(b=>{const on=b.dataset.face===S.face;b.classList.toggle("sel",on);b.setAttribute("aria-selected",on)});
  if(matchMedia("(hover:hover) and (pointer:fine)").matches)$("presetHint").textContent="Click to recall · right-click to save over it";
  const both=DESK.matches;$("faceMove").hidden=!both&&S.face!=="move";$("facePresets").hidden=!both&&S.face!=="presets"}
DESK.addEventListener("change",applyFace);
document.querySelector(".pseg").addEventListener("click",e=>{const b=e.target.closest("[data-face]");if(!b||b.dataset.face===S.face)return;
  buzz();stopMove();S.face=b.dataset.face;store.set("face",S.face);applyFace()});
applyFace();

// movement — continuous velocity while held, always stopped on release
let moving=false,lastSent={p:0,t:0,z:0,f:0},lastAt=0,pendingMove=null,moveTimer=null;
function sendMove(p,t,z,f){
  const d=curDev();if(!d)return;
  pendingMove={p,t,z,f};
  const now=performance.now();
  const flush=()=>{moveTimer=null;if(!pendingMove)return;const m=pendingMove;pendingMove=null;
    if(!moving&&!(m.p||m.t||m.z||m.f))return;
    lastSent=m;lastAt=performance.now();moving=!!(m.p||m.t||m.z||m.f);
    obs.ptz(d.device,"ptz_move",{pan:m.p,tilt:m.t,zoom:m.z,focus:m.f}).catch(fail)};
  if(now-lastAt>90)flush();else if(!moveTimer)moveTimer=setTimeout(flush,90-(now-lastAt));
}
// force=true after a joystick/hold gesture or a Stop button; otherwise only stop if we started a move,
// so switching tabs doesn't cut short a preset recall that is still travelling
function stopMove(force){
  const was=moving||!!pendingMove||!!moveTimer;
  pendingMove=null;clearTimeout(moveTimer);moveTimer=null;moving=false;lastSent={p:0,t:0,z:0,f:0};
  const d=curDev();if(!d||!(force||was))return;
  obs.ptz(d.device,"ptz_stop").catch(()=>{});
}
// Push → share of the Speed slider. Past a small dead zone it starts at MIN and rises gently to 1 at the edge,
// so a light touch isn't a crawl and full push isn't a big jump (was 0→1 with power 1.5: ~30× between the two).
const CURVE={dz:0.12,min:0.25,pow:1.2};
const curve=v=>{const {dz,min,pow}=CURVE,a=Math.abs(v);if(a<dz)return 0;return Math.sign(v)*(min+(1-min)*Math.pow((a-dz)/(1-dz),pow))};

// joystick
(function(){
  const pad=$("pad"),knob=$("knob");let pid=null;
  function at(e){const r=pad.getBoundingClientRect(),R=r.width/2;
    let x=(e.clientX-r.left-R)/R,y=(e.clientY-r.top-R)/R;const m=Math.hypot(x,y);if(m>1){x/=m;y/=m}
    knob.style.transform=`translate(${x*R*0.7}px,${y*R*0.7}px)`;
    // Speed comes from how far the knob is pushed; direction is stretched to a square so the leading axis
    // gets that full speed. Curving x and y separately gave a 45° push only ~55% speed per axis (too slow diagonally).
    // Pushes within ~7° of straight snap to a pure pan/tilt. The smaller axis is boosted (power 0.6) so a push
    // that's only a little off straight still gives a speed the camera acts on: cameras round tiny speeds down
    // to zero, which made diagonals only work right at 45°. E.g. 20° off straight: 0.36 → 0.54.
    const mag=curve(Math.min(1,Math.hypot(x,y))),big=Math.max(Math.abs(x),Math.abs(y))||1;
    const minor=u=>Math.abs(u)<0.12?0:Math.sign(u)*Math.pow(Math.abs(u),0.6);
    const ux=minor(x/big),uy=minor(y/big);
    sendMove(+(mag*ux*S.speed*capOf("pan")).toFixed(4),+(-mag*uy*S.speed*capOf("tilt")).toFixed(4),0,0)}
  // Steers from the first touch, anywhere on the pad (touch-action:none: the page never scrolls from here, so a
  // finger drifting up or down can't cancel the move). Scroll the page from outside the controls.
  let steer=false;
  pad.addEventListener("pointerdown",e=>{if(pid!==null)return;pid=e.pointerId;try{pad.setPointerCapture(pid)}catch{}
    steer=true;pad.classList.add("active");buzz();at(e)});
  pad.addEventListener("pointermove",e=>{if(e.pointerId===pid&&steer)at(e)});
  pad.addEventListener("touchmove",e=>{if(steer)e.preventDefault()},{passive:false});
  const end=e=>{if(e.pointerId!==pid)return;pid=null;const was=steer;steer=false;pad.classList.remove("active");knob.style.transform="";if(was)stopMove(true)};
  pad.addEventListener("pointerup",end);pad.addEventListener("pointercancel",end);pad.addEventListener("lostpointercapture",end);
})();
// hold buttons (direction / zoom / focus): moving starts the moment a finger touches and stops when it lifts.
// touch-action:none (CSS) keeps the page from scrolling under the finger, which would cancel the press mid-move.
function holdButton(btn,start){
  let held=false;
  btn.addEventListener("pointerdown",e=>{if(btn.disabled||held)return;try{btn.setPointerCapture(e.pointerId)}catch{}
    held=true;buzz();btn.classList.add("held");start()});
  btn.addEventListener("touchmove",e=>{if(held)e.preventDefault()},{passive:false});
  const end=()=>{if(!held)return;held=false;btn.classList.remove("held");stopMove(true)};
  ["pointerup","pointercancel","lostpointercapture"].forEach(ev=>btn.addEventListener(ev,end));
  btn.addEventListener("contextmenu",e=>e.preventDefault());
}
// Direction buttons: hold to pan/tilt at the Speed slider's speed, release to stop. Diagonals move both axes
// at full speed. The middle button stops (grey: releasing already stops, this is the spare). Arrows point up = 0°, clockwise.
(()=>{
  const dirs=[[-1,-1,315],[0,-1,0],[1,-1,45],[-1,0,270],null,[1,0,90],[-1,1,225],[0,1,180],[1,1,135]];
  const arrow='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M6 15l6-6 6 6"/></svg>';
  const arrowD='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M12 19V6M7 11l5-5 5 5"/></svg>';
  const dp=$("dpad");
  dp.innerHTML=dirs.map(d=>d?`<button class="${d[0]&&d[1]?"diag":""}" style="--r:${d[2]}deg" data-dx="${d[0]}" data-dy="${d[1]}" aria-label="Move">${d[0]&&d[1]?arrowD:arrow}</button>`
    :`<button class="mid" aria-label="Stop moving">${ICON.stop}</button>`).join("");
  dp.querySelectorAll("[data-dx]").forEach(b=>holdButton(b,()=>sendMove(+(+b.dataset.dx*S.speed*capOf("pan")).toFixed(4),+(-b.dataset.dy*S.speed*capOf("tilt")).toFixed(4),0,0)));
  dp.querySelector(".mid").onclick=()=>{buzz(30);stopMove(true);toast("Stopped")};
})();
// joystick mode has no middle button, so a Stop sits between the zoom buttons
$("btnStopJoy").onclick=()=>{buzz(30);stopMove(true);toast("Stopped")};
function applyCtrl(){const joy=S.ctrl==="joystick";$("pad").hidden=!joy;$("dpad").hidden=joy;$("btnStopJoy").hidden=!joy}
applyCtrl();
document.querySelectorAll("[data-zoom]").forEach(b=>holdButton(b,()=>sendMove(0,0,+(+b.dataset.zoom*Math.max(S.speed,0.3)*capOf("zoom")).toFixed(4),0)));
document.querySelectorAll("[data-focus]").forEach(b=>holdButton(b,()=>sendMove(0,0,0,+(+b.dataset.focus*0.5*capOf("focus")).toFixed(4))));
$("btnAF").onclick=()=>{const d=curDev();if(!d)return;const on=d.state.focus_af_enabled===false;buzz();
  obs.ptz(d.device,"ptz_request_state",{state:{focus_af_enabled:on}}).then(()=>{d.state.focus_af_enabled=on;renderCams()}).catch(fail)};
// ↻ Refresh (⋮ menu, Camera tab): reconnect a frozen picture AND the PTZ link. Network cameras sometimes stall (an
// NDI|HX receiver keeps showing the last frame) or reboot (obs-ptz doesn't reconnect by itself), while OBS reports nothing wrong.
async function refreshPicture(src){
  const r=await obs.call("GetInputSettings",{inputName:src}),k=r.inputKind||"",s=r.inputSettings||{};
  if(/^ndi_source/.test(k)&&s.ndi_source_name){ // DistroAV / obs-ndi: dropping the source and picking it again rebuilds the receiver
    await obs.call("SetInputSettings",{inputName:src,inputSettings:{ndi_source_name:""}});await sleep(800);
    await obs.call("SetInputSettings",{inputName:src,inputSettings:{ndi_source_name:s.ndi_source_name}});return}
  if(k==="ffmpeg_source"||k==="vlc_source"){await obs.call("TriggerMediaInputAction",{inputName:src,mediaAction:"OBS_WEBSOCKET_MEDIA_INPUT_ACTION_RESTART"});return}
  if(k==="browser_source"){await obs.call("PressInputPropertiesButton",{inputName:src,propertyName:"refreshnocache"});return}
  if(k==="dshow_input"&&s.active!==false){ // same as the Deactivate / Activate button in its properties
    await obs.call("SetInputSettings",{inputName:src,inputSettings:{active:false}});await sleep(800);
    await obs.call("SetInputSettings",{inputName:src,inputSettings:{active:true}});return}
  // anything else (obs-gstreamer, RTSP plugins, …): re-applying its own settings makes OBS call the source's
  // update(), which restarts the pipeline/connection
  await obs.call("SetInputSettings",{inputName:src,inputSettings:s});
}
async function refreshPtz(d,gap=2500){
  const r=await obs.call("GetSourceFilterList",{sourceName:d.source});
  const f=(r.filters||[]).find(x=>/^ca\.secretlab\.obs-ptz\./.test(x.filterKind));if(!f)return;
  // connection fields that are text: host/address (IP cameras) or port (serial name, e.g. COM3). A numeric
  // "address" is a serial camera number and a numeric "port" is a UDP/TCP port, so those are left alone.
  const s=f.filterSettings||{},orig={},blank={};
  for(const key of ["host","address","port"])if(typeof s[key]==="string"&&s[key]){orig[key]=s[key];blank[key]=key==="port"?"":"127.0.0.2"}
  if(!Object.keys(orig).length)return;
  const set=v=>obs.call("SetSourceFilterSettings",{sourceName:d.source,filterName:f.filterName,filterSettings:v,overlay:true});
  // obs-ptz needs the dummy address to sit for a moment: switching back within ~1 s never reconnected in testing,
  // 1.5 s and longer always did. 2.5 s leaves a margin.
  await set(blank);await sleep(gap);await set(orig);
}
const ptzConnected=async(d,secs)=>{for(let i=0;i<secs;i++){await sleep(1000);
  const st=await obs.ptz(d.device,"ptz_get_state").catch(()=>null);if(st?.state){d.state=st.state;if(d.state.connected)return true}}return false};
let refreshing=false;
function refreshCamera(){const d=curDev();if(!d||refreshing)return;
  const go=async()=>{refreshing=true;stopMove(true);toast("Reconnecting "+nameOf(d)+"…");
    const errs=[];
    await Promise.all([refreshPicture(picOf(d)).catch(e=>errs.push("picture: "+e.message)),refreshPtz(d).catch(e=>errs.push("PTZ: "+e.message))]);
    delete shotErr[picOf(d)];
    // wait for the camera link to come back; one slower retry if it doesn't (e.g. camera still booting)
    if(!errs.length&&!await ptzConnected(d,5)){await refreshPtz(d,4000).catch(()=>{});await ptzConnected(d,8)}
    refreshing=false;renderCams();loadPresets();
    if(errs.length)toast(errs.join(" · "),true,refreshCamera);
    else toast(d.state.connected?nameOf(d)+" reconnected":nameOf(d)+": picture refreshed, PTZ camera not answering",!d.state.connected,refreshCamera)};
  isLive(d)?confirmSheet("Refresh "+nameOf(d)+"?","This camera is ON AIR. Its picture will drop for a second or two while it reconnects.","Refresh",true,go):go()}
// safety: never leave a camera driving when the page loses focus
document.addEventListener("visibilitychange",()=>{if(document.hidden)stopMove()});
window.addEventListener("blur",()=>{if(moving)stopMove()});
window.addEventListener("pagehide",()=>{if(moving)stopMove()});

// the slider draws its filled part from --p, and a label rides above the handle while dragging (Material 3 slider)
function showSpeed(){const inp=$("speed"),f=(+inp.value-+inp.min)/(+inp.max-+inp.min),t=Math.round(S.speed*100)+"%";
  inp.style.setProperty("--p",(f*100).toFixed(2)+"%");$("speedV").textContent=t;
  const b=$("speedBub");b.textContent=t;b.style.left=(inp.offsetLeft+2+f*(inp.offsetWidth-4))+"px"}
$("speed").insertAdjacentHTML("afterend",'<span class="bub" id="speedBub" aria-hidden="true"></span>');
$("speed").value=S.speed;showSpeed();
$("speed").oninput=e=>{S.speed=+e.target.value;showSpeed();store.set("speed2",S.speed)};
// Scroll-safe slider: the bar itself ignores touches (CSS). Up/down over it scrolls the page, a tap changes
// nothing, and only a sideways drag moves it, relative to where the finger started (no jump to the tap point).
(()=>{
  const box=$("speed").parentElement,inp=$("speed");let id=null,sx=0,sy=0,v0=0,drag=false;
  const min=+inp.min,max=+inp.max,step=+inp.step||0.05;
  box.addEventListener("pointerdown",e=>{if(!e.isPrimary||e.button>0)return;id=e.pointerId;sx=e.clientX;sy=e.clientY;v0=+inp.value;drag=false;
    try{box.setPointerCapture(id)}catch{}});
  box.addEventListener("pointermove",e=>{if(e.pointerId!==id)return;const dx=e.clientX-sx,dy=e.clientY-sy;
    if(!drag){if(Math.abs(dx)>6&&Math.abs(dx)>Math.abs(dy)){drag=true;showSpeed();box.classList.add("drag")}else{if(Math.abs(dy)>10)id=null;return}}
    const v=Math.min(max,Math.max(min,Math.round((v0+dx/inp.offsetWidth*(max-min))/step)*step));
    if(v!==+inp.value){inp.value=v;inp.dispatchEvent(new Event("input"))}});
  box.addEventListener("touchmove",e=>{if(drag&&id!==null)e.preventDefault()},{passive:false});
  const end=e=>{if(e.pointerId===id){id=null;drag=false;box.classList.remove("drag")}};
  box.addEventListener("pointerup",end);box.addEventListener("pointercancel",end);
})();

// presets
const HIK_SPECIAL=/^(Start|Call|Stop|Set|Clear|Remote|Day|Night|Auto|Manual|Restart|Restore|Iris|Focus|Menu|One-?touch|Park|Wiper|Light)\b/i;
async function loadPresets(){
  const d=curDev();if(!d){$("presets").innerHTML="";return}
  let r;try{r=(await obs.ptz(d.device,"ptz_preset_get_list")).return||{}}catch(e){$("presets").innerHTML=`<div class="empty">${esc(e.message)}</div>`;return}
  const all=(r.order||[]).map(o=>r.presets?.[o.id]).filter(Boolean);
  S.presets[d.device]=all;renderPresets();
}
function renderPresets(){
  const d=curDev();const all=(d&&S.presets[d.device])||[];
  let list=all.filter(p=>p.thumbnail||p.store==="local");
  if(S.showAllPresets)list=all.filter(p=>!HIK_SPECIAL.test(p.name||""));
  else if(!list.length)list=all.filter(p=>!HIK_SPECIAL.test(p.name||"")).slice(0,16);
  $("btnAllPresets").textContent=S.showAllPresets?"Main only":"Show all";
  $("presets").innerHTML=list.length?list.map(p=>{const num=(p.id.split(":")[1]||"");
    return`<button class="key" data-preset="${esc(p.id)}"><span class="th" data-pth="${esc(p.id)}">${p.thumbnail?"":esc(num)}</span><span class="kn">${esc(p.name||p.id)}</span></button>`}).join("")
    :`<div class="empty">${d&&d.state.connected?"No presets on this camera yet.":"Camera not connected."}</div>`;
  list.filter(p=>p.thumbnail).forEach(p=>loadThumb(d.device,p.id));
}
async function loadThumb(dev,id){
  const key=dev+"|"+id;
  const apply=u=>{const el=document.querySelector(`[data-pth="${CSS.escape(id)}"]`);if(el){el.style.backgroundImage=`url("${u}")`;el.textContent=""}};
  if(S.thumbs[key])return apply(S.thumbs[key]);
  try{const r=await obs.ptz(dev,"ptz_preset_get_thumbnail",{id});if(r.data){S.thumbs[key]=`data:${r.mime||"image/jpeg"};base64,${r.data}`;if(S.dev===dev)apply(S.thumbs[key])}}catch{}
}
$("btnAllPresets").onclick=()=>{S.showAllPresets=!S.showAllPresets;renderPresets()};
(function(){
  let timer=null,fired=false,startXY=null,ptr="";
  const P=$("presets");
  P.addEventListener("pointerdown",e=>{ptr=e.pointerType;const b=e.target.closest("[data-preset]");if(!b||e.button>0)return;fired=false;startXY=[e.clientX,e.clientY];
    timer=setTimeout(()=>{fired=true;buzz(40);savePreset(b.dataset.preset)},650)});
  P.addEventListener("pointermove",e=>{if(timer&&startXY&&Math.hypot(e.clientX-startXY[0],e.clientY-startXY[1])>12){clearTimeout(timer);timer=null}});
  ["pointerup","pointercancel","pointerleave"].forEach(ev=>P.addEventListener(ev,()=>{clearTimeout(timer);timer=null}));
  // with a mouse, right-click saves over a preset too (a finger's long press can raise contextmenu: that's the hold above)
  P.addEventListener("contextmenu",e=>{e.preventDefault();const b=e.target.closest("[data-preset]");
    if(b&&ptr==="mouse"){clearTimeout(timer);timer=null;savePreset(b.dataset.preset)}});
  P.addEventListener("click",e=>{const b=e.target.closest("[data-preset]");if(!b||fired)return;const d=curDev();if(!d)return;buzz();
    document.querySelectorAll("#presets .key.hit").forEach(x=>x.classList.remove("hit"));b.classList.add("hit");
    obs.ptz(d.device,"ptz_preset_recall",{id:b.dataset.preset}).catch(fail)});
})();
function savePreset(id){
  const d=curDev();if(!d)return;const p=(S.presets[d.device]||[]).find(x=>x.id===id);
  confirmSheet(`Overwrite “${p?.name||id}”?`,`Saves ${nameOf(d)}'s current position into this preset. The old position is lost.`,"Save position",false,
    async()=>{try{await obs.ptz(d.device,"ptz_preset_save",{id});delete S.thumbs[d.device+"|"+id];
      await obs.ptz(d.device,"ptz_preset_capture_thumbnail",{id,if_arrived:false}).catch(()=>{});
      toast("Preset saved");setTimeout(loadPresets,800)}catch(e){fail(e)}});
}
