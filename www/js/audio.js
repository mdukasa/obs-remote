// OBS Remote: the Audio tab's mixer.
// One of the app's scripts, loaded in order by index.html; they share one global scope (see docs/HOW-IT-WORKS.md).
"use strict";
/* ---------- audio ---------- */
async function loadAudio(){
  const [{inputs},special]=await Promise.all([obs.call("GetInputList"),obs.call("GetSpecialInputs")]);
  const sp=new Set(Object.values(special).filter(Boolean));
  // OBS_SOURCE_AUDIO is a per-type flag, so every browser source claims audio. Like OBS's own mixer,
  // only count a browser source when its "Control audio via OBS" (reroute_audio) box is ticked.
  const cand=inputs.filter(i=>(i.inputKindCaps&2));
  const keep=await Promise.all(cand.map(i=>i.unversionedInputKind!=="browser_source"?true
    :obs.call("GetInputSettings",{inputName:i.inputName}).then(r=>r.inputSettings?.reroute_audio===true).catch(()=>false)));
  const aud=cand.filter((_,k)=>keep[k]);
  const [mutes,mons,vols]=await Promise.all([
    Promise.all(aud.map(i=>obs.call("GetInputMute",{inputName:i.inputName}).then(r=>r.inputMuted).catch(()=>null))),
    Promise.all(aud.map(i=>obs.call("GetInputAudioMonitorType",{inputName:i.inputName}).then(r=>r.monitorType).catch(()=>""))),
    Promise.all(aud.map(i=>obs.call("GetInputVolume",{inputName:i.inputName}).then(r=>r.inputVolumeMul).catch(()=>1)))]);
  S.audio=aud.map((i,k)=>({name:i.inputName,muted:mutes[k],mon:mons[k],vol:vols[k],special:sp.has(i.inputName)})).filter(a=>a.muted!==null);
  await loadMixerHidden();
  renderAudio();
}
// Sources hidden in OBS's own Audio Mixer stay hidden here too. obs-websocket can't see that flag, so the
// server on the OBS PC reads it from the scene collection file (/api/mixer-hidden). Without the server: none.
S.mixerHidden=new Set();
async function loadMixerHidden(){
  try{const {currentSceneCollectionName:c}=await obs.call("GetSceneCollectionList");
    const r=await fetch("/api/mixer-hidden?collection="+encodeURIComponent(c),{cache:"no-store"});
    if(r.ok)S.mixerHidden=new Set((await r.json()).hidden||[])}catch{}
}
// OBS writes the file when it saves the collection, so look again now and then
setInterval(()=>{if(obs.ready&&!document.hidden&&S.tab==="tabAudio"&&S.audio)loadMixerHidden().then(renderAudio)},30000);
function renderAudio(){
  const list=S.audio.filter(a=>!S.mixerHidden.has(a.name)&&(S.showAllAudio||a.special||S.liveSources.has(a.name)));
  $("btnAllAudio").textContent=S.showAllAudio?"Live only":"Show all";
  const bar=`<div class="mbar"><i class="cv"></i><i class="hd"></i></div>`;
  $("audio").innerHTML=list.length?list.map(a=>`<div class="arow"><div class="ainfo"><div class="atop"><span class="n">${esc(a.name)}</span><span class="db">−∞ dB</span></div>
      <div class="meter${a.muted?" muted":""}" data-meter="${esc(a.name)}">${bar}${bar}</div></div>
      <button class="amon${monOn(a)?" on":""}" data-mon="${esc(a.name)}" aria-label="Monitor ${esc(a.name)}" title="${monOn(a)?"Heard when you Listen":"Not heard when you Listen"}">${ICON.headphones}</button>
      <button class="mute${a.muted?" muted":""}" data-mute="${esc(a.name)}">${a.muted?ICON.volOff+"Muted":ICON.speaker+"On"}</button></div>`).join("")
    :`<div class="empty">${obs.ready?"No audio sources in the live scene.":"Not connected to OBS."}</div>`;
  renderListen();
}
$("btnAllAudio").onclick=()=>{S.showAllAudio=!S.showAllAudio;renderAudio()};
$("audio").addEventListener("click",e=>{const m=e.target.closest("[data-mon]");if(m){buzz();toggleMonitor(m.dataset.mon);return}
  const b=e.target.closest("[data-mute]");if(!b)return;buzz();obs.call("ToggleInputMute",{inputName:b.dataset.mute}).catch(fail)});
// volume meters: OBS sends InputVolumeMeters ~20x/s ([magnitude, peak, inputPeak] per channel, linear).
// Always subscribed (see OBS.subs); about 9 KB/s, ignored while the Audio tab isn't on screen.
const LV={};
const toDb=m=>m>0?20*Math.log10(m):-100;
// A muted source's level is zeroed in [1], but [2] (before the fader) isn't: like OBS's own mixer, show that
// times the fader, greyed out by the .muted style.
obs.on("InputVolumeMeters",d=>{if(S.tab!=="tabAudio"||document.hidden)return;const now=performance.now();
  for(const i of d.inputs){const L=LV[i.inputName]??={ch:[{db:-100,hold:-100,holdT:0},{db:-100,hold:-100,holdT:0}],at:0};
    const chs=i.inputLevelsMul;if(!chs.length)continue;L.at=now;
    const a=S.audio.find(x=>x.name===i.inputName),muted=a&&a.muted,vol=a&&a.vol!=null?a.vol:1;
    for(let k=0;k<2;k++){const c=chs[Math.min(k,chs.length-1)],p=toDb(muted?c[2]*vol:c[1]),s=L.ch[k]; // mono -> both bars
      if(p>s.db)s.db=p;if(p>=s.hold){s.hold=p;s.holdT=now}}}});
let meterLast=performance.now();
(function meterLoop(now){
  const dt=Math.min((now-meterLast)/1000,0.25);meterLast=now;
  if(S.tab==="tabAudio"&&!document.hidden)for(const m of document.querySelectorAll("[data-meter]")){
    const L=LV[m.dataset.meter],live=L&&now-L.at<1000;m.classList.toggle("idle",!live);
    const bars=m.children;let top=-100;
    for(let k=0;k<2;k++){const s=live?L.ch[k]:{db:-100,hold:-100,holdT:0};
      if(live){s.db=Math.max(s.db-26*dt,-100);if(now-s.holdT>1500)s.hold=Math.max(s.hold-20*dt,s.db)} // OBS-like fall-off + 1.5 s peak hold
      const pct=x=>Math.min(Math.max((x+60)/60,0),1);
      bars[k].firstChild.style.transform=`scaleX(${1-pct(s.db)})`;
      const hd=bars[k].lastChild;hd.style.left=pct(s.hold)*100+"%";hd.style.opacity=s.hold>-60?.9:0;
      top=Math.max(top,s.hold)}
    m.previousElementSibling.lastChild.textContent=top>-60?`${top.toFixed(1)} dB`:"−∞ dB"}
  requestAnimationFrame(meterLoop)})(performance.now());
obs.on("InputAudioMonitorTypeChanged",d=>{const a=S.audio.find(x=>x.name===d.inputName);if(a){a.mon=d.monitorType;renderAudio()}});
obs.on("InputVolumeChanged",d=>{const a=S.audio.find(x=>x.name===d.inputName);if(a)a.vol=d.inputVolumeMul});
obs.on("InputMuteStateChanged",d=>{const a=S.audio.find(x=>x.name===d.inputName);if(a){a.muted=d.inputMuted;renderAudio()}});
["InputCreated","InputRemoved","InputNameChanged"].forEach(ev=>obs.on(ev,()=>loadAudio().catch(()=>{})));
// ticking/unticking "Control audio via OBS" in OBS updates the list straight away
obs.on("InputSettingsChanged",d=>{if("reroute_audio" in (d.inputSettings||{}))loadAudio().catch(()=>{})});
obs.on("SourceFilterSettingsChanged",d=>{const dev=S.devices.find(x=>x.source===d.sourceName);if(dev)loadCaps(dev.source).then(c=>dev.caps=c)});
