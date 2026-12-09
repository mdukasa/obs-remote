// OBS Remote: going live on YouTube through OBS's broadcast dialog on the PC.
// One of the app's scripts, loaded in order by index.html; they share one global scope (see docs/HOW-IT-WORKS.md).
"use strict";
/* ---------- Go live on YouTube (OBS signed in to a YouTube account) ----------
   Signed in (rather than using a stream key), OBS won't stream until its "YouTube Broadcast Setup" dialog is filled
   in on the PC, and obs-websocket can't do that. So the phone asks the same questions, starting from OBS's
   remembered YouTube settings, and the server (youtube.py) fills in that dialog. The saved settings stay as they were. */
const YT_PRIVACY=[["public","Public"],["unlisted","Unlisted"],["private","Private"]];
const YT_LATENCY=[["normal","Normal"],["low","Low"],["ultraLow","Ultra low"]];
const YT_CATEGORY=[["17","Sports"],["19","Travel and Events"],["20","Gaming"],["22","People and blogs"],["23","Comedy"],["24","Entertainment"],
  ["25","News and Politics"],["26","How-to and Style"],["27","Education"],["28","Science and Technology"],["29","Non-profits and Activism"]];
const ytParam=n=>obs.call("GetProfileParameter",{parameterCategory:"YouTube",parameterName:n}).then(r=>r.parameterValue??"");
async function ytAccount(){
  try{const s=(await obs.call("GetStreamServiceSettings")).streamServiceSettings||{};
    // Signed in = OBS keeps a YouTube login for this profile. (Not "no stream key": after a broadcast OBS keeps
    // that broadcast's key in the settings.) If OBS turns out to have no Manage Broadcast button, youtube.ps1 says
    // noAccount and the phone just starts the stream.
    if(!/youtube/i.test(s.service||""))return null;
    const auth=(await obs.call("GetProfileParameter",{parameterCategory:"Auth",parameterName:"Type"})).parameterValue||"";
    if(!/youtube/i.test(auth))return null;
    // the dialog is filled in by this page's own server, so it must be running on the OBS PC
    const r=await fetch("/api/obs",{cache:"no-store"});if(!r.ok||(await r.json()).running===null)return null;
    const k=["Title","Description","Privacy","CategoryID","Latency","MadeForKids","DVR","ChannelName"];
    const v=Object.fromEntries(await Promise.all(k.map(async n=>[n,await ytParam(n)])));
    return v.ChannelName?v:null}  // OBS saves the channel name when it signs in
  catch{return null}}
function ytSheet(v){
  const opts=(list,cur,def)=>{const c=list.some(x=>x[0]===cur)?cur:def;return list.map(([k,n])=>`<option value="${k}"${k===c?" selected":""}>${n}</option>`).join("")};
  const on=x=>/^(true|1)$/i.test(x);
  sheet(`<h3>Go live on YouTube</h3><p>${v.ChannelName?`Channel: ${esc(v.ChannelName)}. `:""}OBS needs these before it can start. They're filled in on the PC for you.</p>
    <div class="field"><label for="ytTitle">Title</label><input id="ytTitle" maxlength="100" value="${esc(v.Title||"")}"></div>
    <div class="field"><label for="ytDesc">Description</label><textarea id="ytDesc" maxlength="5000">${esc(v.Description||"")}</textarea></div>
    <div class="ytrow"><div class="field"><label for="ytPriv">Privacy</label><select id="ytPriv">${opts(YT_PRIVACY,v.Privacy,"public")}</select></div>
      <div class="field"><label for="ytLat">Latency</label><select id="ytLat">${opts(YT_LATENCY,v.Latency,"normal")}</select></div></div>
    <div class="field"><label for="ytCat">Category</label><select id="ytCat">${opts(YT_CATEGORY,v.CategoryID,"29")}</select></div>
    <label class="tog"><span><b>Made for kids</b><small>YouTube's audience setting</small></span><input type="checkbox" class="sw" id="ytKids"${on(v.MadeForKids)?" checked":""}></label>
    <label class="tog"><span><b>Let viewers rewind</b><small>YouTube's DVR option</small></span><input type="checkbox" class="sw" id="ytDvr"${v.DVR===""||on(v.DVR)?" checked":""}></label>
    <div class="btns"><button data-close>Cancel</button><button class="danger" id="ytGo">Go live</button></div>`,
    close=>$("ytGo").onclick=()=>{const t=$("ytTitle").value.trim();if(!t){toast("Give the broadcast a title",true);return $("ytTitle").focus()}
      const pick=(list,id)=>list.find(x=>x[0]===$(id).value);
      ytGoLive({title:t,description:$("ytDesc").value,privacy:pick(YT_PRIVACY,"ytPriv"),latency:pick(YT_LATENCY,"ytLat"),
        category:pick(YT_CATEGORY,"ytCat"),kids:$("ytKids").checked,dvr:$("ytDvr").checked})})}
let ytBusy=false;  // one Go live at a time: a second tap mustn't run the PC's dialog again
async function ytGoLive(f){if(ytBusy)return;buzz();
  const lock=on=>on?$("scrim").dataset.lock=1:delete $("scrim").dataset.lock;
  sheet(`<h3>Going live…</h3><p>Setting up the broadcast in OBS on the PC. This takes a few seconds.</p><div class="busy" role="progressbar" aria-label="Going live"></div>`);lock(true);
  ytBusy=true;
  try{
    const r=await fetch("/api/youtube/golive",{method:"POST",headers:{"X-OBS-Remote":"1","X-OBS-Remote-Key":await authKey(),"Content-Type":"application/json"},
      body:JSON.stringify({title:f.title,description:f.description,privacy:f.privacy[0],category:f.category[0],latency:f.latency[0],kids:f.kids,dvr:f.dvr,dryRun:!!f.dryRun})});
    const j=await r.json().catch(()=>({}));
    if(j.noAccount&&!f.dryRun){await obs.call("StartStream");lock(false);$("scrim").classList.remove("show");return toast("Stream starting")}
    if(!r.ok||!j.ok){
      // The stream is what counts: if OBS is live anyway (the dialog was finished some other way), say so.
      // (give it a few seconds: OBS connects to YouTube just after the PC side finishes)
      let live=false;
      for(let i=0;i<8&&!f.dryRun&&!live;i++){live=await obs.call("GetStreamStatus").then(x=>x.outputActive).catch(()=>false);if(!live)await new Promise(z=>setTimeout(z,750))}
      if(!live)throw new Error(j.error||`The OBS PC said ${r.status}`)}
    lock(false);$("scrim").classList.remove("show");toast(f.dryRun?j.error:"Going live on YouTube")}
  catch(e){lock(false);sheet(`<h3>Couldn't go live</h3><p>${esc(e.message)}</p><div class="btns one"><button data-close>OK</button></div>`)}
  finally{ytBusy=false}}
obs.on("StreamStateChanged",()=>loadOutputs().catch(()=>{}));
obs.on("RecordStateChanged",()=>loadOutputs().catch(()=>{}));
// timecodes in the tags tick while something is running; stats only while the ⋮ menu shows them
setInterval(()=>{if(!obs.ready||document.hidden)return;const menu=!$("menu").hidden;
  if(menu||S.stream.outputActive||S.rec.outputActive||$("oStream"))loadOutputs(menu).catch(()=>{})},1000);

/* Advanced Scene Switcher (obs-advanced-scene-switcher plugin): start/stop its automatic scene switching.
   S.ass = true/false when OBS has the plugin, null when it doesn't (nothing about it is shown). Its switch is the
   "Auto switch" button left of TAKE on the Switcher tab. */
const ASS="AdvancedSceneSwitcher";S.ass=null;
function renderAss(){
  // left of TAKE: "Auto switch" with its state underneath; blue while OBS may change scenes by itself
  const b=$("btnAss"),on=!!S.ass;b.hidden=!obs.ready||S.ass===null;
  b.classList.toggle("on",on);b.setAttribute("aria-pressed",on);
  b.innerHTML=`${ICON.shuffle}<span><small>Auto switch</small><b>${on?"On":"Off"}</b></span>`;
  b.title=on?"Scene switcher on: OBS may change scenes by itself":"Scene switcher off: only you change scenes";
  layoutTake();showDockTab()}
// The Buttons tab needs both: dock buttons in the saved scene collection, and the plugin loaded in OBS to run them
// (a collection saved before the plugin was removed can still list its macros).
function showDockTab(){
  const has=S.dock.length>0&&S.ass!==null,nav=$("navButtons");if(nav.hidden===!has)return;
  nav.hidden=!has;document.querySelector("nav .wrap").style.setProperty("--tabs",has?4:3);
  if(!has&&S.tab==="tabButtons")document.querySelector('nav [data-tab="tabLive"]').click()}
// the row under the monitors: TAKE in Studio Mode, Auto switch when OBS has the plugin; gone when neither
function layoutTake(){$("takeRow").hidden=$("btnTake").hidden&&$("btnAss").hidden}
async function loadAss(){
  try{S.ass=!!(await obs.call("CallVendorRequest",{vendorName:ASS,requestType:"IsAdvancedSceneSwitcherRunning",requestData:{}})).responseData?.isRunning}
  catch{S.ass=null}
  renderAss();
}
function toggleAss(){
  const on=!S.ass,go=()=>obs.call("CallVendorRequest",{vendorName:ASS,requestType:on?"AdvancedSceneSwitcherStart":"AdvancedSceneSwitcherStop",requestData:{}})
    .then(()=>{S.ass=on;renderAss();toast(on?"Scene switcher on":"Scene switcher off")}).catch(fail).finally(()=>setTimeout(loadAss,800));
  if(on&&S.stream?.outputActive)confirmSheet("Turn on Scene switcher?","You're live: it may change the program scene straight away, following its rules in OBS.","Turn on",false,go);
  else go();
}
// a tap asks for the change; the pill follows what OBS reports
$("btnAss").onclick=()=>{buzz(15);toggleAss()};
obs.on("VendorEvent",d=>{if(d.vendorName===ASS&&/^AdvancedSceneSwitcher(Started|Stopped)$/.test(d.eventType)){S.ass=d.eventType.endsWith("Started");renderAss()}});
setInterval(()=>{if(obs.ready&&!document.hidden&&S.ass!==null)loadAss()},10000);  // in case an event was missed
