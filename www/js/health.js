// OBS Remote: the health strip, a warning under the header before a problem spoils the service.
// One of the app's scripts, loaded in order by index.html; they share one global scope (see docs/HOW-IT-WORKS.md).
"use strict";
/* Every 2 s while connected and on screen it asks OBS for GetStats (S.stream and S.rec come from loadOutputs, which
   polls every second while either is running) and keeps the last 30 s (HCFG). Frame counters are judged over that window,
   not since OBS started, so an old hiccup doesn't keep the warning up and a new one shows within seconds:
   - stream dropping frames: the network can't keep up (GetStreamStatus outputSkippedFrames / outputTotalFrames)
   - encoder skipping frames: the PC can't encode fast enough (GetStats outputSkippedFrames / outputTotalFrames)
   - rendering missing frames, only while streaming or recording: the graphics card can't keep up (GetStats renderSkippedFrames / renderTotalFrames)
   - CPU: OBS's own CPU use, averaged over the window
   - disk: free space where OBS records (availableDiskSpace, MB); while recording, how many minutes that is
   Nothing shows while all is well. A problem has to last 3 polls in a row (6 s) before it shows, and a warning stays
   up 15 s after its cause clears, so it doesn't flicker. Tapping it
   explains what to do; "Hide" there hides those warnings until one gets worse or a new one starts. */
// How touchy it is. The first version (12 s window, 0.5%, shown at once) warned too often at MMIC: an idle OBS there
// skipped 8 rendering frames in 90 s in small bursts, up to 2.3% of a 12 s window (measured 2026-12-09). A scene
// change or a camera reconnecting skips a few frames, which is normal. Now a warning needs a lasting problem.
const HCFG={
  window:30000,     // judge frame counters over the last 30 s
  minFrames:250,    // ...and only with at least this many frames in it (10 s at 25 fps)
  warn:0.01,bad:0.05,  // share of frames lost (stream, encoder): amber over 1%, red over 5%
  renderWarn:0.05,renderBad:0.15,  // rendering skips a few anyway (MMIC sits near 3%): amber over 5%, red over 15%,
                                   // and only while streaming or recording, when a missed frame is actually seen
  lossyPolls:3,     // ...and frames lost in at least 3 separate 2 s polls of the window, so one burst isn't enough
  cpuWarn:90,cpuBad:97,cpuSamples:10,  // OBS's CPU averaged over the window, with at least 10 samples (20 s)
  confirm:3,        // a problem must show in this many polls in a row (6 s) before the strip comes up
  linger:15000,     // and the strip stays this long after it clears, so it doesn't flicker
};
const HEALTH={samples:[],shown:{},hidden:{},streak:{}};
const HEALTH_RULES={
  net:{title:"Stream dropping frames",why:"The internet upload can't keep up. Lower the stream's bitrate in OBS (Settings, Output), or stop other uploads on the network."},
  encoder:{title:"Encoder overloaded",why:"The PC can't encode the video fast enough. In OBS's Output settings use a hardware encoder (NVENC, QuickSync or AMF) or a faster preset, or lower the output resolution."},
  render:{title:"OBS missing frames",why:"The graphics card can't keep up. Close other programs on the PC, remove unused sources, or lower OBS's output resolution or frame rate."},
  cpu:{title:"OBS PC busy",why:"OBS is using most of the PC's processor. Close other programs on the PC. If it stays high, use a hardware encoder."},
  disk:{title:"Disk nearly full",why:"There's little space left where OBS records. Free some up, or recording stops when the disk is full."},
};
const pct=x=>(x*100).toFixed(x<0.1?1:0)+"%";
const gb=mb=>(mb/1024).toFixed(mb<10240?1:0)+" GB";
// Fraction of frames lost between the oldest and newest sample for one pair of counters, or null if too few frames.
// Null too when frames were lost in fewer than HCFG.lossyPolls of the polls: a single burst, not a lasting problem.
function lostShare(ss,part,skip,total){const a=ss[0][part],b=ss[ss.length-1][part];
  const t=(b[total]??0)-(a[total]??0);if(t<HCFG.minFrames)return null;
  let lossy=0;for(let i=1;i<ss.length;i++)if((ss[i][part][skip]??0)>(ss[i-1][part][skip]??0))lossy++;
  if(lossy<HCFG.lossyPolls)return null;
  return Math.max(0,((b[skip]??0)-(a[skip]??0))/t)}
function healthIssues(){
  const ss=HEALTH.samples;if(ss.length<2)return[];
  const a=ss[0],b=ss[ss.length-1],out=[];
  const add=(key,level,value)=>out.push({key,level,value,...HEALTH_RULES[key]});
  if(b.streaming&&a.streaming){const x=lostShare(ss,"stream","outputSkippedFrames","outputTotalFrames");
    if(x!==null&&x>HCFG.warn)add("net",x>HCFG.bad?2:1,pct(x)+" of frames")}
  {const x=lostShare(ss,"stats","outputSkippedFrames","outputTotalFrames");
    if(x!==null&&x>HCFG.warn)add("encoder",x>HCFG.bad?2:1,pct(x)+" of frames skipped")}
  const out_=s=>s.streaming||s.rec?.outputActive;
  if(out_(a)&&out_(b)){const x=lostShare(ss,"stats","renderSkippedFrames","renderTotalFrames");
    if(x!==null&&x>HCFG.renderWarn)add("render",x>HCFG.renderBad?2:1,pct(x)+" of frames missed")}
  {const cpu=ss.reduce((n,s)=>n+(s.stats.cpuUsage||0),0)/ss.length;
    if(ss.length>=HCFG.cpuSamples&&cpu>HCFG.cpuWarn)add("cpu",cpu>HCFG.cpuBad?2:1,cpu.toFixed(0)+"% CPU")}
  {const mb=b.stats.availableDiskSpace;
    if(typeof mb==="number"&&mb>0&&mb<10240){
      // while recording: minutes left at the rate the recording has been growing
      let left="";if(b.rec?.outputActive&&a.rec?.outputActive){const bytes=(b.rec.outputBytes??0)-(a.rec.outputBytes??0),s=(b.t-a.t)/1000;
        if(bytes>0&&s>0)left=`, about ${Math.floor(mb*1048576/(bytes/s)/60)} min of recording`}
      add("disk",mb<3072?2:1,gb(mb)+" free"+left)}}
  return out}
async function healthPoll(){
  if(!obs.ready||document.hidden)return;
  let stats;try{stats=await obs.call("GetStats")}catch{return}
  S.stats=stats;renderHeadStats();
  const t=performance.now(),streaming=!!S.stream.outputActive;
  HEALTH.samples.push({t,stats,streaming,stream:{...S.stream},rec:{...S.rec}});
  while(HEALTH.samples.length>2&&t-HEALTH.samples[0].t>HCFG.window)HEALTH.samples.shift();
  const now=healthIssues(),seen=new Set(now.map(i=>i.key));
  for(const k in HEALTH.streak)if(!seen.has(k))delete HEALTH.streak[k];
  for(const i of now){HEALTH.streak[i.key]=(HEALTH.streak[i.key]||0)+1;
    // the disk doesn't flicker, so it needs no confirming; frame and CPU problems must last
    if(HEALTH.streak[i.key]>=HCFG.confirm||i.key==="disk"||HEALTH.shown[i.key])HEALTH.shown[i.key]={...i,until:t+HCFG.linger}}
  for(const k in HEALTH.shown)if(HEALTH.shown[k].until<t){delete HEALTH.shown[k];delete HEALTH.hidden[k]}
  renderHealth()}
// desktop header: CPU, dropped frames and disk space at a glance (the strip below still speaks up for real problems)
function renderHeadStats(){const el=$("hstats"),p=obs.ready&&statsParts();el.hidden=!p;if(!p)return;
  const mb=S.stats.availableDiskSpace;
  el.innerHTML=`<span>CPU <b>${esc(p.cpu)}</b></span><span>Dropped <b>${esc(p.dropped)}</b></span>${mb>0?`<span>Disk <b>${gb(mb)}</b></span>`:""}`}
function renderHealth(){
  const list=Object.values(HEALTH.shown).sort((x,y)=>y.level-x.level);
  const vis=list.filter(i=>!(HEALTH.hidden[i.key]>=i.level)),el=$("health");
  el.hidden=!vis.length||!obs.ready;
  if(vis.length){const top=vis[0];el.className="health "+(top.level>1?"bad":"warn");
    $("healthT").innerHTML=`<b>${esc(top.title)}</b> ${esc(top.value)}${vis.length>1?` <span class="hmore">+${vis.length-1} more</span>`:""}`}
  if($("healthList"))$("healthList").innerHTML=healthRows(list)}
function healthRows(list){
  if(!list.length)return`<div class="hrow ok"><b>All fine now</b><span>The problem has cleared.</span></div>`;
  return list.map(i=>`<div class="hrow ${i.level>1?"bad":"warn"}"><b>${esc(i.title)}: ${esc(i.value)}</b><span>${esc(i.why)}</span></div>`).join("")}
function openHealth(){buzz();
  sheet(`<h3>OBS needs attention</h3><div id="healthList">${healthRows(Object.values(HEALTH.shown).sort((x,y)=>y.level-x.level))}</div>
    <div class="btns"><button id="healthHide">Hide for now</button><button data-close>OK</button></div>`,close=>{
    $("healthHide").onclick=()=>{for(const i of Object.values(HEALTH.shown))HEALTH.hidden[i.key]=i.level;renderHealth();close();
      toast("Hidden until it gets worse")}})}
$("health").onclick=openHealth;
setInterval(healthPoll,2000);
obs.on("close",()=>{HEALTH.samples=[];HEALTH.shown={};renderHealth();renderHeadStats()});
