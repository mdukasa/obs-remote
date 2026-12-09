// OBS Remote: the obs-websocket v5 client, and the SHA-256 its login needs on plain http://.
// One of the app's scripts, loaded in order by index.html; they share one global scope (see docs/HOW-IT-WORKS.md).
"use strict";
// Installable app: browsers only allow service workers (and so the "Install app" option) on https:// pages and on
// localhost, not on plain http://192.168... addresses. Where that rule allows it, register one.
if("serviceWorker" in navigator&&isSecureContext)navigator.serviceWorker.register("sw.js").catch(()=>{});
/* ---------- SHA-256 (crypto.subtle is unavailable on plain http:// LAN pages) ---------- */
function sha256(msg){
  const K=[],H=[];
  for(let n=2,c=0;c<64;n++){let p=true;for(let f=2;f*f<=n;f++)if(n%f===0){p=false;break}
    if(p){const fr=x=>((x-Math.floor(x))*4294967296)|0;if(c<8)H[c]=fr(Math.pow(n,1/2));K[c++]=fr(Math.pow(n,1/3))}}
  const l=msg.length,bl=((l+9+63)>>6)<<6,b=new Uint8Array(bl);b.set(msg);b[l]=0x80;
  const dv=new DataView(b.buffer);dv.setUint32(bl-4,(l*8)>>>0);dv.setUint32(bl-8,Math.floor(l*8/4294967296));
  const W=new Int32Array(64);
  for(let i=0;i<bl;i+=64){
    for(let t=0;t<16;t++)W[t]=dv.getInt32(i+t*4);
    for(let t=16;t<64;t++){const x=W[t-15],y=W[t-2];
      W[t]=(W[t-16]+((x>>>7|x<<25)^(x>>>18|x<<14)^(x>>>3))+W[t-7]+((y>>>17|y<<15)^(y>>>19|y<<13)^(y>>>10)))|0}
    let[a,bb,c,d,e,f,g,h]=H;
    for(let t=0;t<64;t++){
      const t1=(h+((e>>>6|e<<26)^(e>>>11|e<<21)^(e>>>25|e<<7))+((e&f)^(~e&g))+K[t]+W[t])|0;
      const t2=(((a>>>2|a<<30)^(a>>>13|a<<19)^(a>>>22|a<<10))+((a&bb)^(a&c)^(bb&c)))|0;
      h=g;g=f;f=e;e=(d+t1)|0;d=c;c=bb;bb=a;a=(t1+t2)|0}
    H[0]=(H[0]+a)|0;H[1]=(H[1]+bb)|0;H[2]=(H[2]+c)|0;H[3]=(H[3]+d)|0;H[4]=(H[4]+e)|0;H[5]=(H[5]+f)|0;H[6]=(H[6]+g)|0;H[7]=(H[7]+h)|0}
  const out=new Uint8Array(32),ov=new DataView(out.buffer);H.forEach((v,i)=>ov.setInt32(i*4,v));return out}
const b64=u8=>btoa(String.fromCharCode(...u8));
const sha64=s=>b64(sha256(new TextEncoder().encode(s)));
// Proof for the OBS PC's own actions (Listen, Start OBS, Go live, Update) that this phone knows OBS's websocket password,
// without sending it: hash a one-time challenge from the server with it (auth.py). A copied header is useless once used.
async function authKey(){
  const r=await fetch("/api/challenge",{cache:"no-store"});if(!r.ok)throw new Error(`The OBS PC said ${r.status}`);
  const {nonce}=await r.json();return nonce+"."+sha64(nonce+":"+sha64("obs-remote-listen:"+cfg.pw))}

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
  connect(url,password){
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
          const d={rpcVersion:1,eventSubscriptions:this.subs};
          if(m.d.authentication){const{salt,challenge}=m.d.authentication;d.authentication=sha64(sha64(password+salt)+challenge)}
          ws.send(JSON.stringify({op:1,d}));
        }else if(m.op===2){clearTimeout(giveUp);this.ready=true;settled=true;resolve();this.emit("open")}
        else if(m.op===5){this.emit(m.d.eventType,m.d.eventData||{});this.emit("*",m.d)}
        else if(m.op===7){const p=this.pending.get(m.d.requestId);if(!p)return;this.pending.delete(m.d.requestId);
          const st=m.d.requestStatus;st.result?p.res(m.d.responseData||{}):p.rej(Object.assign(new Error(st.comment||("OBS error "+st.code)),{code:st.code}))}
      };
      ws.onclose=ev=>{const was=this.ready;this.ready=false;
        this.pending.forEach(p=>p.rej(new Error("disconnected")));this.pending.clear();
        if(!settled){settled=true;reject(new Error(ev.code===4009?"Wrong OBS websocket password":"Can't reach OBS ("+ev.code+")"))}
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
