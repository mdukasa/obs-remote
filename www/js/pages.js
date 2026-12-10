// OBS Remote: tabs, the ⋮ menu, full-screen pages (settings, connection, about) and self-update.
// One of the app's scripts, loaded in order by index.html; they share one global scope (see docs/HOW-IT-WORKS.md).
"use strict";
/* ---------- tabs ----------
   Which tabs are on screen comes from shown() (ui.js): one on a phone; on a tablet or computer the Switcher plus
   the rail's tab, and on a desktop-sized screen the Audio mixer too. applyTabs() shows those and freshens each
   one as it comes into view. */
const TABS=["tabLive","tabCam","tabAudio","tabButtons"];
let onScreen=new Set(["tabLive"]);
function tabShown(t){
  if(t==="tabCam"&&obs.ready)loadDevices().catch(fail);
  if(t==="tabCam")requestAnimationFrame(()=>{camInd();camFade();camNudge();camWake()});
  if(t==="tabLive")loadSceneThumbs();
  if(t==="tabAudio"&&obs.ready)loadMixerHidden().then(renderAudio);
  if(t==="tabButtons"&&obs.ready)loadDock()}
function applyTabs(){
  // desktop: the mixer sits under the scenes; otherwise it's a tab in the rail (on a phone the rail is invisible)
  const slot=DESK.matches?$("mixSlot"):$("rail");if($("tabAudio").parentNode!==slot)slot.appendChild($("tabAudio"));
  $("railAudio").hidden=DESK.matches;
  const now=new Set(TABS.filter(shown)),rt=railTab();
  TABS.forEach(t=>$(t).classList.toggle("sel",now.has(t)));
  document.querySelectorAll("nav [data-tab]").forEach(x=>x.classList.toggle("sel",x.dataset.tab===S.tab));placeNavInd();
  const rb=[...document.querySelectorAll("#railNav [data-rail]")];
  rb.forEach(x=>{const on=x.dataset.rail===rt;x.classList.toggle("sel",on);x.setAttribute("aria-selected",on)});
  $("railNav").hidden=rb.filter(x=>!x.hidden).length<2;  // just Camera: no tabs to pick from
  if(onScreen.has("tabCam")&&!now.has("tabCam"))stopMove();
  for(const t of now)if(!onScreen.has(t))tabShown(t);
  onScreen=now}
// phone tab bar: one blue capsule that slides to the chosen tab, with the camera chips' motion (app.css .navind).
// It jumps without sliding the first time, after the bar was hidden, and when the window changes size.
function placeNavInd(jump){const ind=$("navInd"),b=document.querySelector("nav [data-tab].sel");
  if(!b||!b.offsetWidth){ind.style.opacity="0";return}
  ind.classList.toggle("jump",!!jump||ind.style.opacity!=="1");
  ind.style.width=b.offsetWidth+"px";ind.style.transform=`translateX(${b.offsetLeft}px)`;ind.style.opacity="1"}
addEventListener("resize",()=>placeNavInd(true));
document.querySelectorAll("nav [data-tab]").forEach(b=>b.onclick=()=>{
  stopMove();S.tab=b.dataset.tab;closeMenu();applyTabs();
  hello();  // other phones see which tab this one is on
  window.scrollTo(0,0)});
document.querySelectorAll("#railNav [data-rail]").forEach(b=>b.onclick=()=>{
  if(b.dataset.rail===railTab())return;
  buzz();stopMove();S.rail=b.dataset.rail;store.set("rail",S.rail);closeMenu();applyTabs();hello();$("rail").scrollTop=0});
// a tablet turned round, or a computer's window resized past a breakpoint
WIDE.addEventListener("change",()=>{closeMenu();applyTabs();hello()});
DESK.addEventListener("change",()=>{closeMenu();applyTabs();hello()});
applyTabs();

/* ---------- ⋮ menu: stats, refresh camera, settings ---------- */
function renderMenuStats(){const el=$("mStats");if(!el)return;const p=statsParts();
  el.innerHTML=p?`<div><b>${p.cpu}</b><span>CPU</span></div><div><b>${p.fps}</b><span>fps</span></div><div><b>${p.dropped}</b><span>Dropped</span></div>`:`<div><b>–</b><span>CPU</span></div><div><b>–</b><span>fps</span></div><div><b>–</b><span>Dropped</span></div>`;
  const x=p?.extra||[];$("mStatsX").innerHTML=x.map(([l,v])=>`<div>${esc(l)}<b>${esc(v)}</b></div>`).join("");$("mStatsX").hidden=!x.length}
function renderMenu(){
  const m=$("menu"),d=curDev(),upd=!!(S.upd?.update&&!S.upd.blocked);
  m.innerHTML=(obs.ready?`<div class="mstatsw"><div class="mstats" id="mStats"></div><div class="mstats-x" id="mStatsX" hidden></div></div>`:"")
    +(obs.ready&&shown("tabCam")&&d?`<button class="mi" id="mRefresh">${ICON.refresh}<span class="grow">Refresh camera<small>Reconnect ${esc(nameOf(d))}'s picture and control</small></span></button>`:"")
    +`<button class="mi" id="mSettings">${ICON.sliders}<span class="grow">Settings</span>${upd?'<span class="bdot"></span>':""}</button>`;
  renderMenuStats();
  if($("mRefresh"))$("mRefresh").onclick=()=>{closeMenu();refreshCamera()};
  $("mSettings").onclick=()=>{closeMenu();openSettings()}}
function openMenu(){renderMenu();$("menu").hidden=false;if(obs.ready)loadOutputs(true).catch(()=>{})}
function closeMenu(){$("menu").hidden=true}
$("btnMore").onclick=e=>{e.stopPropagation();buzz();$("menu").hidden?openMenu():closeMenu()};
document.addEventListener("click",e=>{if(!$("menu").hidden&&!e.target.closest("#menu,#btnMore"))closeMenu()});

/* ---------- full-screen pages ---------- */
const pageState={pg1:null,pg2:null};  // which page each layer shows, so it can be redrawn when something changes
function page(id,kind,title,body,{back=true,act="",bind}={}){
  const el=$(id),keep=pageState[id]===kind&&el.classList.contains("show")?el.querySelector(".pbody")?.scrollTop:0;
  pageState[id]=kind;
  el.innerHTML=`<div class="ph"><div class="wrap">${back?`<button class="back" aria-label="Back">${ICON.back}</button>`:'<span style="width:8px"></span>'}<h3>${title}</h3>${act}</div></div><div class="pbody"><div class="wrap">${body}</div></div>`;
  el.classList.add("show");el.querySelector(".pbody").scrollTop=keep||0;
  if(back)el.querySelector(".back").onclick=()=>closePage(id);
  bind&&bind(el)}
function closePage(id){$(id).classList.remove("show");pageState[id]=null;if(id==="pg2"&&pageState.pg1==="settings")openSettings()}
// (the Connection page isn't redrawn: that would wipe a password half typed in)
function renderPageIfOpen(){if(pageState.pg1==="settings")openSettings();if(pageState.pg2==="scenes")openScenes();if(pageState.pg2==="dock")openDock()}
// Escape / the phone's back gesture on a page closes it
addEventListener("keydown",e=>{if(e.key!=="Escape")return;if(!$("menu").hidden)return closeMenu();
  if($("scrim").classList.contains("show")&&!$("scrim").dataset.lock)return $("scrim").classList.remove("show");
  closeTopPage()});
function closeTopPage(){if(pageState.pg2&&!(forced&&pageState.pg2==="connection"))return closePage("pg2");if(pageState.pg1&&!forced)closePage("pg1")}
$("pscrim").onclick=closeTopPage;  // tablet or computer: a click beside the window

/* Settings: who a change affects decides where it sits. Changes apply at once; only Connect has a button. */
const QNOTE={smooth:"25 fps. About 5 Mbit/s of Wi-Fi while a picture is on screen.",balanced:"10 fps. Fine on most Wi-Fi.",saver:"2 fps. Use this on mobile data."};
const segH=(key,opts)=>`<div class="seg" data-set="${key}" style="grid-template-columns:repeat(${opts.length},1fr)">${opts.map(([v,t])=>`<button data-v="${v}" class="${S[key]===v?"sel":""}">${t}</button>`).join("")}</div>`;
function openSettings(){
  const u=S.upd,upd=u?.update&&!u.blocked;
  const dev=WIDE.matches?(FINE.matches?"This computer":"This tablet"):"This phone";
  page("pg1","settings","Settings",`<div class="cols"><div class="col">
    ${upd?`<div class="updc"><div><b>Version ${esc(u.latest)} is ready</b><span>You have ${esc(u.version)}. OBS keeps running while it updates.</span></div><button id="sUpdate">Update</button></div>`:""}
    <div class="sl">${ICON.wifi}Connection</div>
    <div class="list"><button class="row nav" id="sConn"><span class="cdot${obs.ready?"":" off"}"></span><span class="grow">${obs.ready?`Connected to ${esc(SECURE?location.hostname.split(".")[0]:cfg.host)}`:S.conn==="wait"?"Connecting…":"Not connected"}<small>${obs.ready?esc(S.collection||"OBS")+" · "+viaText():"Tap to check the PC's address and password"}</small></span></button></div>
    <div class="sl">${ICON[WIDE.matches&&FINE.matches?"monitor":"phone"]}${dev}</div>
    <div class="list">
      <label class="row"><span class="grow">Name<small>What others using OBS Remote see</small></span><input class="nm" id="sName" maxlength="30" autocomplete="off" placeholder="${esc(guessedName)}" value="${esc(S.phoneName)}"></label>
      <div class="rowx"><b>Picture</b>${segH("quality",[["smooth","Smooth"],["balanced","Balanced"],["saver","Data saver"]])}</div>
      <div class="rowx"><b>Camera controls</b>${segH("ctrl",[["buttons","Buttons"],["joystick","Joystick"]])}</div>
      <label class="row"><span class="grow">Keep the screen on<small>${canWake()?"While OBS Remote is open on screen":"Needs the PC's secure (https) address: see Tailscale in OBS Remote's window on the PC"}</small></span><input type="checkbox" class="sw" id="sAwake"${S.awake&&canWake()?" checked":""}${canWake()?"":" disabled"}></label>
      <label class="row"><span class="grow">Keyboard shortcuts<small>Space = TAKE, 1–9 = scenes, arrows and + − move the camera. Press ? for the list</small></span><input type="checkbox" class="sw" id="sKeys"${S.keys?" checked":""}></label>
    </div>
    <div class="foot" id="qNote">${QNOTE[S.quality]||""}</div>
    </div><div class="col">
    ${obs.ready?`<div class="sl">${ICON.monitor}OBS <span class="who">Changes it for everyone</span></div>
    <div class="list">
      <label class="row"><span class="grow">Studio Mode<small>${S.studio?"Preview a scene first, then TAKE it":"Off: tapping a scene puts it straight on air"}</small></span><input type="checkbox" class="sw" id="sStudio"${S.studio?" checked":""}></label>
      <label class="row" id="sFixRow" hidden><span class="grow">Fix frozen NDI cameras<small id="sFixInfo"></small></span><input type="checkbox" class="sw" id="sFix"></label>
    </div>
    <div class="foot" id="sFixFoot" hidden>Runs on the OBS PC, even with no phone open. After 20 seconds of the exact same frame from a camera that was moving, it reselects that camera's NDI source, at most once a minute. It never moves a camera or changes scenes.</div>`:""}
    <div class="sl">${ICON.info}About</div>
    <div class="list">
      <div class="row"><span class="grow">OBS Remote</span><span class="v">${esc(u?.version||"")}</span></div>
      ${S.obsVersion?`<div class="row"><span class="grow">OBS Studio</span><span class="v">${esc(S.obsVersion)}</span></div>`:""}
      ${u&&!upd?`<button class="row" id="sCheck"><span class="grow">${u.update&&u.blocked?esc(u.latest)+" is available<small>"+esc(u.blocked)+"</small>":u.latest?"Up to date":"Couldn't check for updates<small>Is the OBS PC online?</small>"}</span><span class="v">Check now</span></button>`:""}
    </div></div></div>`,{bind:el=>{
    $("sConn").onclick=()=>openConnection(false);
    $("sName").onchange=e=>{S.phoneName=e.target.value.replace(/\s+/g," ").trim().slice(0,30);store.set("phoneName",S.phoneName);hello()};
    $("sAwake").onchange=e=>{buzz();S.awake=e.target.checked;store.set("awake",S.awake);keepAwake()};
    $("sKeys").onchange=e=>{buzz();S.keys=e.target.checked;store.set("keys",S.keys)};
    el.querySelectorAll(".seg").forEach(g=>g.addEventListener("click",e=>{const b=e.target.closest("[data-v]");if(!b)return;buzz();
      g.querySelectorAll("button").forEach(x=>x.classList.toggle("sel",x===b));const k=g.dataset.set;S[k]=b.dataset.v;store.set(k,S[k]);
      if(k==="quality")$("qNote").textContent=QNOTE[S.quality];else{stopMove();applyCtrl()}}));
    if($("sStudio"))$("sStudio").onchange=e=>{buzz();obs.call("SetStudioModeEnabled",{studioModeEnabled:e.target.checked}).then(()=>toast(e.target.checked?"Studio Mode on in OBS":"Studio Mode off in OBS")).catch(fail)};
    if($("sUpdate"))$("sUpdate").onclick=confirmUpdate;
    if($("sCheck"))$("sCheck").onclick=async()=>{const b=$("sCheck");b.disabled=true;b.querySelector(".v").textContent="Checking…";
      await checkUpdate(true);if(S.upd&&!S.upd.update&&S.upd.latest)toast(`You have the latest version (${S.upd.version}).`);openSettings()};
    loadAutofix()}})}
// Fix frozen NDI cameras (runs in server.py, see autofix.py). Shown only when that server answers.
const APPSET={realm:"OBS_WEBSOCKET_DATA_REALM_PROFILE",slotName:"obs-remote.settings"};
async function loadAutofix(){
  if(!$("sFix"))return;
  let a;try{const r=await fetch("/api/autofix",{cache:"no-store"});if(!r.ok)return;a=await r.json()}catch{return}
  if(!$("sFix"))return;
  const t=x=>new Date(x*1000).toLocaleTimeString([],{hour:"2-digit",minute:"2-digit"});
  const today=a.events.filter(e=>new Date(e.t*1000).toDateString()===new Date().toDateString());
  const last=a.events[a.events.length-1];
  $("sFixInfo").textContent=!a.enabled?"Off":!a.running?`Not running: ${a.error||"can't reach OBS"}`
    :!a.watching.length?"No NDI cameras to watch."
    :`Watching ${a.watching.join(", ")}.`+(last?` Last fix: ${last.source} at ${t(last.t)} (${today.length} today).`:" No freezes so far.");
  $("sFix").checked=!!a.enabled;$("sFixRow").hidden=$("sFixFoot").hidden=false;
  $("sFix").onchange=e=>{buzz();obs.call("SetPersistentData",{...APPSET,slotValue:{autofix:e.target.checked}})
    .then(()=>{toast(e.target.checked?"Fixing frozen cameras":"Not fixing frozen cameras");setTimeout(loadAutofix,1500)}).catch(fail)}}

/* Connection: who you're connected to; scanning the setup window's QR code is the easy way in.
   forced = no password yet, or the saved one was refused: this page stays until a connection works. */
let forced=false;
function openConnection(force){
  if(force)forced=true;
  const layer=forced?"pg1":"pg2",open=forced||!obs.ready;
  page(layer,"connection","Connection",`
    ${obs.ready?`<div class="list" style="margin-top:14px"><div class="row"><span class="cdot"></span><span class="grow">Connected<small>${esc(S.collection||"OBS")} · ${esc(SECURE?location.hostname:cfg.host)} · ${viaText()}</small></span></div></div>`:""}
    <div class="sl">${forced?"Connect to OBS":"Connect to another PC"}</div>
    <div class="list"><div class="qr">${ICON.qr}<p><b>Scan the code on the PC</b>Open OBS Remote on the OBS PC. Point this phone's camera at the QR code in its window.</p></div></div>
    <details class="hand"${open?" open":""}><summary>Enter the details by hand</summary>
      <div class="list flist">
        <div class="field"${SECURE?" hidden":""}><label for="cHost">OBS PC address</label><input id="cHost" value="${esc(cfg.host)}" inputmode="url" autocapitalize="off" autocomplete="off"></div>
        <div class="field"${SECURE?" hidden":""}><label for="cPort">Port</label><input id="cPort" value="${esc(cfg.port)}" inputmode="numeric"></div>
        <div class="field"><label for="cPw">Password</label><input id="cPw" type="password" value="${esc(cfg.pw)}" autocomplete="current-password"></div>
      </div>
      <div class="foot">The password is in OBS, under Tools › WebSocket Server Settings.</div>
      <button class="wide" id="cGo">Connect</button>
    </details>`,{back:!forced,bind:()=>{
    $("cGo").onclick=()=>{buzz();
      cfg.host=$("cHost").value.trim()||cfg.host;cfg.port=+$("cPort").value||4455;cfg.pw=$("cPw").value;
      store.set("host",cfg.host);store.set("port",cfg.port);store.set("pw",cfg.pw);
      // Close the page straight away, as the old Save & connect did: if OBS turns out to be closed, the Start OBS
      // offer underneath must be visible. A wrong password brings this page back (connect → openConnection(true)).
      forced=false;["pg1","pg2"].forEach(id=>{if(pageState[id]==="connection")closePage(id)});
      $("imgCam").removeAttribute("src");toast("Connecting to "+cfg.host+"…");obs.close();retry=0;connect()}}})}
function closeForced(){if(!forced)return;forced=false;closePage("pg1");$("pg2").classList.remove("show");pageState.pg2=null}

/* Scenes: one list with search. Tap a row to use it; star it to make it a key on the Switcher. */
function openScenes(){
  const nf=S.scenes.filter(n=>S.fav.has(n)).length,typed=pageState.pg2==="scenes"?$("find")?.value||"":"";
  page("pg2","scenes","Scenes",`<input class="find" id="find" placeholder="Find a scene" autocomplete="off" aria-label="Find a scene">
    <div class="list" id="allList">${S.scenes.map(n=>{const c=n===S.program?"pgm":n===S.preview?"pvw":"",f=S.fav.has(n);
      return `<div class="srow ${c}" data-name="${esc(n.toLowerCase())}"><button class="suse" data-use="${esc(n)}"><span class="sth"><img data-th="${esc(n)}" alt=""${S.sthumbs[n]?` src="${S.sthumbs[n]}"`:""}></span><span class="grow">${esc(n)}${c?`<small>${c==="pgm"?"On air":"In preview"}</small>`:""}</span></button><button class="star${f?" on":""}" data-star="${esc(n)}" aria-label="Favourite ${esc(n)}" aria-pressed="${f}">${f?ICON.starOn:ICON.star}</button></div>`}).join("")}</div>
    <div class="foot">${nf?`${nf} starred: only these are keys on the Switcher, plus whatever is on air or in preview. Saved in OBS for every phone.`:"Nothing starred: every scene is a key on the Switcher. Star a few to keep it short. Saved in OBS for every phone."}</div>`,
  {act:nf?`<button class="act" id="clearFav">Clear stars</button>`:"",bind:el=>{
    const q=$("find");q.oninput=()=>{const s=q.value.toLowerCase();el.querySelectorAll(".srow").forEach(r=>r.hidden=!r.dataset.name.includes(s))};
    if(typed){q.value=typed;q.oninput()}
    if($("clearFav"))$("clearFav").onclick=()=>{buzz();S.fav.clear();saveFavs();renderScenes();openScenes()};
    $("allList").onclick=e=>{const u=e.target.closest("[data-use]"),f=e.target.closest("[data-star]");
      if(f){buzz();const n=f.dataset.star;S.fav.has(n)?S.fav.delete(n):S.fav.add(n);saveFavs();renderScenes();
        openScenes();return}
      if(u){closePage("pg2");useScene(u.dataset.use)}}}});
  // thumbnails for rows that don't have one yet
  (async()=>{for(const n of S.scenes){if(pageState.pg2!=="scenes")break;if(!S.sthumbs[n])await sceneThumb(n)}})()}

/* ---------- keep the screen on ----------
   Screen Wake Lock: only in a secure context (the https address, or localhost), and only while the page is on
   screen; the browser lets go when it's hidden, so it's asked for again each time the page comes back. */
let wakeLock=null;
const canWake=()=>isSecureContext&&"wakeLock" in navigator;
async function keepAwake(){
  if(!canWake())return;
  if(S.awake&&!document.hidden){
    if(wakeLock)return;
    try{wakeLock=await navigator.wakeLock.request("screen");wakeLock.addEventListener("release",()=>{wakeLock=null})}catch{wakeLock=null}}
  else if(wakeLock){const w=wakeLock;wakeLock=null;w.release().catch(()=>{})}}
document.addEventListener("visibilitychange",keepAwake);

/* ---------- self-update ----------
   server.py compares its VERSION with the one on GitHub and, on request, downloads main and restarts itself.
   OBS isn't touched. A page served some other way has no /api and nothing about updates shows. */
S.upd=null;
async function checkUpdate(fresh){  // fresh: ask GitHub now instead of the server's 10-minute cache
  try{const r=await fetch("/api/version"+(fresh?"?fresh=1":""),{cache:"no-store"});S.upd=r.ok?await r.json():null}catch{S.upd=null}
  $("btnMore").classList.toggle("badge",!!(S.upd?.update&&!S.upd.blocked))}
function confirmUpdate(){const u=S.upd;if(!u)return;
  // release notes (GitHub markdown, shown as plain text) above the usual explanation
  const notes=(u.notes||"").replace(/\r/g,"").replace(/^#+\s*/gm,"").replace(/\*\*|__|`/g,"").trim();
  confirmSheet(`Update to ${u.latest}?`,
    (notes?(notes.length>600?notes.slice(0,600)+"…":notes)+"\n\n":"")+
    "The OBS PC downloads the new version from GitHub and restarts the app's web server. OBS itself keeps running. Phones reload in a few seconds.",
    "Update",false,runUpdate)}
async function runUpdate(){
  toast("Updating…");
  let j={};try{const r=await fetch("/api/update",{method:"POST",headers:{"X-OBS-Remote":"1","X-OBS-Remote-Key":await authKey()}});j=await r.json().catch(()=>({}));if(!r.ok)throw new Error(j.error||"Update failed")}
  catch(e){toast(e.message||"Update failed",true,runUpdate);return}
  toast(`Updated to ${j.version}. Reloading…`);
  for(let i=0;i<90;i++){await sleep(1000); // wait for the restarted server, then load the new page
    try{const v=await (await fetch("/api/version",{cache:"no-store"})).json();if(v.version===j.version){location.reload();return}}catch{}}
  toast("The app server didn't come back. On the OBS PC, open OBS Remote from the Start menu.",true)}
checkUpdate();setInterval(checkUpdate,6*3600e3);
obs.on("open",()=>obs.call("GetVersion").then(v=>{S.obsVersion=v.obsVersion}).catch(()=>{}));
