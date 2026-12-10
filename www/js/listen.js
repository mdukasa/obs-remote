// OBS Remote: Listen: OBS's monitored sound on the phone.
// One of the app's scripts, loaded in order by index.html; they share one global scope (see docs/HOW-IT-WORKS.md).
"use strict";
/* ---------- listen on the phone ---------- */
// The server on the OBS PC records OBS's audio monitoring device (Settings → Audio → Advanced) and streams it as
// raw 24 kHz mono 16-bit PCM (listen.py). Only sources set to monitor in OBS are heard: the headphone button on
// each audio row switches a source between "Monitor Off" and "Monitor and Output".
// Nothing plays, and the server records nothing, until someone taps Listen.
const monOn=a=>a.mon==="OBS_MONITORING_TYPE_MONITOR_AND_OUTPUT"||a.mon==="OBS_MONITORING_TYPE_MONITOR_ONLY";
function toggleMonitor(name){const a=S.audio.find(x=>x.name===name);if(!a)return;
  obs.call("SetInputAudioMonitorType",{inputName:name,monitorType:monOn(a)?"OBS_MONITORING_TYPE_NONE":"OBS_MONITORING_TYPE_MONITOR_AND_OUTPUT"}).catch(fail)}
const LISTEN_RATE=24000;
const player={ctx:null,ctrl:null,next:0,on:false,
  async start(){
    if(this.on)return;
    try{if(navigator.audioSession)navigator.audioSession.type="playback"}catch{} // iPhone: play even with the silent switch on
    this.ctx??=new (window.AudioContext||window.webkitAudioContext)();
    this.ctx.resume();  // must happen inside the tap
    this.on=true;this.next=0;renderListen();
    const ctrl=this.ctrl=new AbortController();
    try{
      const r=await fetch("/api/listen",{headers:{"X-OBS-Remote-Key":await authKey()},signal:ctrl.signal,cache:"no-store"});
      if(!r.ok)throw new Error((await r.json().catch(()=>({}))).error||`The OBS PC said ${r.status}`);
      const rd=r.body.getReader();let rest=null;
      for(;;){const {value,done}=await rd.read();if(done)break;
        let b=value;if(rest){const m=new Uint8Array(rest.length+b.length);m.set(rest);m.set(b,rest.length);b=m;rest=null}
        if(b.length&1){rest=b.slice(-1);b=b.subarray(0,b.length-1)}
        if(b.length)this.play(new Int16Array(b.slice().buffer))}
      if(ctrl===this.ctrl){const st=await (await fetch("/api/listen-state",{cache:"no-store"})).json().catch(()=>({}));
        throw new Error(st.error?`Can't record ${st.device||"the monitoring device"}: ${st.error}`:"Listening stopped")}
    }catch(e){if(ctrl===this.ctrl&&e.name!=="AbortError")toast(e.message,true,()=>$("btnListen").click())}
    finally{if(ctrl===this.ctrl)this.stop()}},
  play(i16){const c=this.ctx,n=i16.length,buf=c.createBuffer(1,n,LISTEN_RATE),ch=buf.getChannelData(0);
    for(let k=0;k<n;k++)ch[k]=i16[k]/32768;
    const src=c.createBufferSource();src.buffer=buf;src.connect(c.destination);const now=c.currentTime;
    // ~150 ms cushion against Wi-Fi hiccups; if it grows past 600 ms, skip ahead so the delay stays short
    if(this.next<now+0.03||this.next>now+0.6)this.next=now+0.15;
    src.start(this.next);this.next+=n/LISTEN_RATE},
  stop(){this.on=false;const c=this.ctrl;this.ctrl=null;try{c&&c.abort()}catch{}renderListen()}};
function renderListen(){const b=$("btnListen"),on=player.on,mon=(S.audio||[]).filter(monOn).map(a=>a.name),n=mon.length;
  b.hidden=false;$("listenNote").hidden=false;b.classList.toggle("on",on);b.setAttribute("aria-pressed",on);
  b.querySelector(".lic").innerHTML=on?ICON.stop:ICON.headphones;
  $("listenT").textContent=on?"Stop listening":(WIDE.matches?"Listen here":"Listen on this phone");
  // what Listen will play: the monitored sources (headphones lit below)
  const what=n>2?`${n} monitored sources`:mon.join(" and ");
  $("listenS").textContent=on?`Playing ${what||"OBS's monitoring"} · about 0.2 s behind`
    :n?`Plays ${what}`:"Nothing monitored yet: tap headphones below"}
$("btnListen").onclick=()=>{buzz();player.on?player.stop():player.start()};
addEventListener("pagehide",()=>player.stop());
