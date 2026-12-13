// OBS Remote: connecting to OBS, and Start OBS when it's closed.
// One of the app's scripts, loaded in order by index.html; they share one global scope (see docs/HOW-IT-WORKS.md).
"use strict";
/* ---------- connection ---------- */
let retry=0,retryT;
S.conn="wait";
function setConn(state,label){S.conn=state;$("connDot").className="conn "+(state==="ok"?"ok":state==="wait"?"wait":"");
  if(state!=="ok")$("title").textContent="OBS Remote";
  $("sub").textContent=label;renderOutputs();renderPageIfOpen()}
// Over Tailscale or the local network? The installer shares the PC's LAN address over Tailscale, so the same icon
// works both ways; the server says which way this connection came in. Asked again on every (re)connect.
S.via="";
const viaText=()=>SECURE?"secure, via Tailscale":S.via?"via Tailscale":"local network";
// Where OBS is: always through the app's server (/ws), which logs in to OBS for this signed-in device.
const obsUrl=()=>`${SECURE?"wss":"ws"}://${location.host}/ws`;
async function checkVia(){
  try{S.via=(await (await fetch("/api/net",{cache:"no-store"})).json()).tailscale?"Tailscale":""}catch{S.via=""}
  if(obs.ready)$("sub").textContent="OBS · "+viaText()}
async function connect(){
  clearTimeout(retryT);setConn("wait","Connecting…");
  try{
    await obs.connect(obsUrl());
    retry=0;setConn("ok","OBS · "+viaText());showDown(null);checkVia();await loadAll();
  }catch(e){
    setConn("err","Not connected");checkObsDown();
    // a refused /ws may just mean the session ended: ask (a 401 signs this page out)
    fetch("/api/session",{cache:"no-store"}).then(r=>r.json()).then(s=>{if(!s.user)signedOut()}).catch(()=>{});
    if(/login/i.test(e.message))toast("OBS refused OBS Remote's login on the PC. Open OBS Remote's window on the PC and check OBS.",true);
    retryT=setTimeout(connect,Math.min(1000*2**retry++,10000))}
}
obs.on("close",()=>{setConn("err","Reconnecting…");renderAss();retryT=setTimeout(connect,1000);setTimeout(checkObsDown,800)});
// Don't wait for a slow failed connection to find out OBS is down: ask the app's server every 3 s meanwhile.
setInterval(()=>{if(!obs.ready&&!document.hidden)checkObsDown()},3000);
// OBS closed or crashed: the app's server on the OBS PC can say so, and start it again (Start OBS).
function showDown(st){const box=$("obsDown");
  if(!st||obs.ready){box.hidden=true;return}
  box.hidden=false;
  const say=(t,s,btn,force)=>{$("downT").textContent=t;$("downS").textContent=s;$("btnStartObs").hidden=!btn;$("btnStartObs").dataset.force=force?"1":""};
  if(st.starting)return say("Starting OBS…","It connects by itself once OBS is up.");
  if(st.running===false)return say("OBS is closed on the PC",st.canStart?"Not running, or it crashed.":"Not running, and OBS Remote can't find it to start it.",st.canStart);
  // its window has gone but the program hasn't finished quitting (server.py obs_state)
  if(st.closing){const mins=Math.floor(st.stuckFor/60),forceAfter=st.forceAfter??15;
    if(st.stuckFor<forceAfter)return say("OBS is closing…","Its window has gone; it should finish in a moment.");
    return say("OBS is stuck closing",`Its window has gone, but it hasn't quit${mins?` for ${mins} min`:""}. Start OBS ends it and starts OBS again.`,st.canStart,true)}
  say("OBS isn't answering","It's open, but its WebSocket server isn't on. In OBS: Tools > WebSocket Server Settings.")}
let startingUntil=0;
async function checkObsDown(){
  if(obs.ready)return showDown(null);
  if(Date.now()<startingUntil)return showDown({starting:true});
  try{const r=await fetch("/api/obs",{cache:"no-store"});if(!r.ok)throw 0;const st=await r.json();if(st.running===null)throw 0;showDown(st)}
  catch{showDown(null)}}  // an older server or not on the OBS PC: say nothing extra
$("btnStartObs").onclick=()=>{buzz();const force=!!$("btnStartObs").dataset.force;
  if(!force)return startObs(false);
  confirmSheet("Start OBS again?","The copy of OBS that's stuck closing will be ended first. Your scenes were saved when it began closing.","Start OBS",false,()=>startObs(true))};
async function startObs(force){
  try{const r=await fetch("/api/obs/start",{method:"POST",headers:{"X-OBS-Remote":"1","Content-Type":"application/json"},body:JSON.stringify({force})});
    const j=await r.json().catch(()=>({}));if(!r.ok&&(force||r.status!==409))throw new Error(j.error||`The OBS PC said ${r.status}`);
    startingUntil=Date.now()+45000;showDown({starting:true});toast("Starting OBS…");
    clearTimeout(retryT);retry=0;retryT=setTimeout(connect,4000)}
  catch(e){toast(e.message,true,()=>startObs(force))}};

async function loadAll(){
  await Promise.all([loadScenes(),loadOutputs(),loadAudio(),loadDevices(),loadTransitions(),loadAss(),loadDock()]).catch(fail);
}
obs.on("CurrentSceneCollectionChanged",()=>loadAll());
