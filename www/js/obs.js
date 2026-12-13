// OBS Remote: the obs-websocket v5 client. The app's server logs in to OBS for this signed-in device (server.py ws_login).
// One of the app's scripts, loaded in order by index.html; they share one global scope (see docs/HOW-IT-WORKS.md).
"use strict";
// Installable app: browsers only allow service workers (and so the "Install app" option) on https:// pages and on
// localhost, not on plain http://192.168... addresses. Where that rule allows it, register one.
if("serviceWorker" in navigator&&isSecureContext)navigator.serviceWorker.register("sw.js").catch(()=>{});
/* ---------- obs-websocket v5 client ---------- */
class OBS{
  constructor(){this.ws=null;this.id=0;this.pending=new Map();this.handlers={};this.ready=false;this.subs=1|4|8|16|64|512|1024|(1<<16)}
  // Subscriptions are set once, at login. Never change them with op 3 (Reidentify): obs-websocket 5.x
  // miscounts its volume-meter listeners when a Reidentify arrives as the connection closes (a phone
  // locking does exactly that). Each miss lowers the count for good, and once it's low enough OBS stops
  // sending levels to every client until OBS restarts.
  on(ev,fn){(this.handlers[ev]??=[]).push(fn)}
  off(ev,fn){this.handlers[ev]=(this.handlers[ev]||[]).filter(f=>f!==fn)}
  emit(ev,d){(this.handlers[ev]||[]).forEach(f=>{try{f(d)}catch(e){console.error(e)}})}
  connect(url){
    this.close();
    return new Promise((resolve,reject)=>{
      let ws;try{ws=new WebSocket(url,"obswebsocket.json")}catch(e){return reject(e)}
      this.ws=ws;let settled=false;
      // With OBS closed, Windows Firewall often drops the attempt silently instead of refusing it, so the browser
      // would wait ~20 s. Give up after 6 s (the retry loop tries again).
      const giveUp=setTimeout(()=>{if(!settled&&this.ws===ws)try{ws.close()}catch{}},6000);
      ws.onmessage=ev=>{
        const m=JSON.parse(ev.data);
        if(m.op===0){ // Hello
          ws.send(JSON.stringify({op:1,d:{rpcVersion:1,eventSubscriptions:this.subs}}));
        }else if(m.op===2){clearTimeout(giveUp);this.ready=true;settled=true;resolve();this.emit("open")}
        else if(m.op===5){this.emit(m.d.eventType,m.d.eventData||{});this.emit("*",m.d)}
        else if(m.op===7){const p=this.pending.get(m.d.requestId);if(!p)return;this.pending.delete(m.d.requestId);
          const st=m.d.requestStatus;st.result?p.res(m.d.responseData||{}):p.rej(Object.assign(new Error(st.comment||("OBS error "+st.code)),{code:st.code}))}
      };
      ws.onclose=ev=>{const was=this.ready;this.ready=false;
        this.pending.forEach(p=>p.rej(new Error("disconnected")));this.pending.clear();
        if(!settled){settled=true;reject(new Error(ev.code===4009?"OBS refused OBS Remote's login on the PC":"Can't reach OBS ("+ev.code+")"))}
        if(was)this.emit("close",ev)};
      ws.onerror=()=>{};
    })}
  // Closing on purpose (e.g. Connect on the Connection page) must also fail the requests still waiting for an answer:
  // the picture loop awaits one, and left pending it would wait forever (black picture until the page reloads).
  close(){if(this.ws){this.ws.onclose=null;try{this.ws.close()}catch{}this.ws=null}this.ready=false;
    this.pending.forEach(p=>p.rej(new Error("disconnected")));this.pending.clear()}
  call(requestType,requestData,timeout=10000){
    if(!this.ready)return Promise.reject(new Error("Not connected"));
    const requestId=String(++this.id);
    return new Promise((res,rej)=>{
      const t=setTimeout(()=>{if(this.pending.delete(requestId))rej(new Error("OBS didn't answer"))},timeout);
      this.pending.set(requestId,{res:v=>{clearTimeout(t);res(v)},rej:e=>{clearTimeout(t);rej(e)}});
      this.ws.send(JSON.stringify({op:6,d:{requestType,requestId,requestData}}))})}
  ptz(device,requestType,data={}){
    return this.call("CallVendorRequest",{vendorName:"obs-ptz",requestType,requestData:{device,...data}})
      .then(r=>{const d=r.responseData||{};if(d.error)throw new Error(d.message||d.error);return d})}
}
