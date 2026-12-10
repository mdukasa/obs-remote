// OBS Remote: who else has the app open, so two people don't fight over the switcher.
// One of the app's scripts, loaded in order by index.html; they share one global scope (see docs/HOW-IT-WORKS.md).
"use strict";
/* Every 15 s while the page is on screen it says hello to the app's server on the OBS PC (POST /api/hello, server.py
   PEERS) with a random id of its own, the name set in Settings and the tab it's on, and gets back everyone else.
   Hidden or closed, it says goodbye (or just stops, and drops off after 45 s). The header shows a people button with
   the number of others when there are any; tapping it lists them. Someone new opening the app gets a toast. */
const TAB_NAME={tabLive:"Switcher",tabCam:"Camera",tabAudio:"Audio",tabButtons:"Buttons"};
S.peerId=store.get("peerId","");
if(!/^[A-Za-z0-9_-]{8,40}$/.test(S.peerId)){
  S.peerId=Array.from(crypto.getRandomValues(new Uint8Array(12)),b=>"abcdefghijklmnopqrstuvwxyz0123456789"[b%36]).join("");store.set("peerId",S.peerId)}
S.phoneName=store.get("phoneName","");
S.peers=null;  // null until the first answer; then the others, oldest first
// A name until the user sets one: the model where the browser tells it (Android Chrome), else the kind of device.
let guessedName=/iPhone/.test(navigator.userAgent)?"iPhone":/iPad|Macintosh.*Mobile/.test(navigator.userAgent)?"iPad"
  :/Android/.test(navigator.userAgent)?"Android phone":/Windows/.test(navigator.userAgent)?"Windows PC":/Mac/.test(navigator.userAgent)?"Mac":"A phone";
navigator.userAgentData?.getHighEntropyValues?.(["model"]).then(v=>{if(v.model)guessedName=v.model}).catch(()=>{});
const phoneName=()=>S.phoneName||guessedName;
let helloBusy=false,helloOff=false;
async function hello(away){
  if(cfg.pw===undefined||helloOff||(helloBusy&&!away))return;
  helloBusy=true;
  try{
    const r=await fetch("/api/hello",{method:"POST",keepalive:!!away,cache:"no-store",
      headers:{"X-OBS-Remote":"1","X-OBS-Remote-Key":await authKey(),"Content-Type":"application/json"},
      body:JSON.stringify({id:S.peerId,name:phoneName(),tab:curTab(),away:!!away})});
    if(r.status===404){helloOff=true;return}  // an older server on the PC
    if(!r.ok||away)return;
    const others=(await r.json()).others||[];
    if(S.peers){const known=new Set(S.peers.map(p=>p.id));
      const fresh=others.filter(p=>!known.has(p.id));
      if(fresh.length)toast(fresh.length===1?`${fresh[0].name} opened OBS Remote`:`${fresh.length} more phones opened OBS Remote`)}
    S.peers=others;renderPeers()}
  catch{}finally{helloBusy=false}}
function renderPeers(){const n=S.peers?.length||0,b=$("btnPeers");
  b.hidden=!n;$("peersN").textContent=n||"";
  b.ariaLabel=n===1?"1 other phone has OBS Remote open":`${n} other phones have OBS Remote open`;
  if($("peerList"))$("peerList").innerHTML=peerRows()}
const ago=s=>s<60?"just now":s<3600?`${Math.floor(s/60)} min`:`${Math.floor(s/3600)} h ${Math.floor(s/60)%60} min`;
function peerRows(){
  if(!S.peers?.length)return`<div class="row"><span class="grow">No one else right now</span></div>`;
  return S.peers.map(p=>`<div class="row">${ICON.phone}<span class="grow">${esc(p.name)}<small>${p.tab?`On ${TAB_NAME[p.tab]}`:"Open"}${shown(p.tab)?" (same as you)":""} · ${p.since<60?"opened just now":"open "+ago(p.since)}${p.tailscale?" · over Tailscale":""}</small></span></div>`).join("")}
function openPeers(){buzz();
  sheet(`<h3>Also using OBS Remote</h3><p>Everyone controls the same OBS, so agree who switches scenes.</p>
    <div class="list" id="peerList">${peerRows()}</div>
    <p class="peer-me">This phone shows as <b>${esc(phoneName())}</b>. Change it in Settings.</p>
    <div class="btns one"><button data-close>Done</button></div>`);hello()}
$("btnPeers").onclick=openPeers;
setInterval(()=>{if(!document.hidden)hello()},15000);
document.addEventListener("visibilitychange",()=>hello(document.hidden));
window.addEventListener("pagehide",()=>hello(true));
