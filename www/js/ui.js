// OBS Remote: helpers, icons, saved settings and the app's state.
// One of the app's scripts, loaded in order by index.html; they share one global scope (see docs/HOW-IT-WORKS.md).
"use strict";
/* ---------- helpers ---------- */
const $=id=>document.getElementById(id);
/* ---------- icons ----------
   One line-icon style for the whole app: 24x24, 2 px strokes, round ends, drawn in the text colour.
   Static markup uses <i class="ic" data-i="name"></i>, filled in when the script starts. */
const svgI=d=>`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const ICON={
  wifi:svgI('<path d="M2 8.8a15 15 0 0 1 20 0M5 12.4a10 10 0 0 1 14 0M8.5 15.9a5 5 0 0 1 7 0"/><circle cx="12" cy="19.5" r="1"/>'),
  monitor:svgI('<rect x="3" y="5" width="18" height="12" rx="2"/><path d="M8 21h8M12 17v4"/>'),
  switcher:svgI('<rect x="3" y="4" width="8" height="7" rx="1.5"/><rect x="13" y="4" width="8" height="7" rx="1.5"/><rect x="3" y="14" width="5" height="6" rx="1"/><rect x="9.5" y="14" width="5" height="6" rx="1"/><rect x="16" y="14" width="5" height="6" rx="1"/>'),
  mixer:svgI('<path d="M6 4v16M12 4v16M18 4v16"/><rect x="4" y="13" width="4" height="3" rx="1" fill="currentColor"/><rect x="10" y="7" width="4" height="3" rx="1" fill="currentColor"/><rect x="16" y="11" width="4" height="3" rx="1" fill="currentColor"/>'),
  camera:svgI('<path d="M15 10l5-3v10l-5-3z"/><rect x="3" y="6" width="12" height="12" rx="2"/>'),
  phone:svgI('<rect x="6" y="2.5" width="12" height="19" rx="2.5"/><path d="M11 18.5h2"/>'),
  info:svgI('<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>'),
  more:svgI('<circle cx="12" cy="5" r="1.3"/><circle cx="12" cy="12" r="1.3"/><circle cx="12" cy="19" r="1.3"/>'),
  sliders:svgI('<path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/>'),
  back:svgI('<path d="M15 5l-7 7 7 7"/>'),
  qr:svgI('<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><path d="M14 14h3v3h-3zM20 14v.01M14 20h.01M17 20h4v-3"/>'),
  star:svgI('<path d="M12 3l2.8 5.8 6.2.9-4.5 4.4 1.1 6.2L12 17.4l-5.6 2.9 1.1-6.2L3 9.7l6.2-.9z"/>'),
  starOn:'<svg viewBox="0 0 24 24" fill="currentColor" stroke="currentColor" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><path d="M12 3l2.8 5.8 6.2.9-4.5 4.4 1.1 6.2L12 17.4l-5.6 2.9 1.1-6.2L3 9.7l6.2-.9z"/></svg>',
  gauge:svgI('<path d="M4 17a8 8 0 1 1 16 0"/><path d="M12 17l4-5"/>'),
  dpad:svgI('<path d="M9 3h6v6h6v6h-6v6H9v-6H3V9h6z"/>'),
  speaker:svgI('<path d="M11 5L6 9H3v6h3l5 4z"/><path d="M15.5 8.5a5 5 0 0 1 0 7"/>'),
  shuffle:svgI('<path d="M16 3h5v5M4 20L21 3M21 16v5h-5M15 15l6 6M4 4l5 5"/>'),
  headphones:svgI('<path d="M3 18v-6a9 9 0 0 1 18 0v6"/><path d="M21 19a2 2 0 0 1-2 2h-1v-6h3zM3 19a2 2 0 0 0 2 2h1v-6H3z"/>'),
  take:svgI('<path d="M4 12h15M13 6l6 6-6 6"/>'),
  broadcast:svgI('<circle cx="12" cy="12" r="2"/><path d="M16.24 7.76a6 6 0 0 1 0 8.49M7.76 16.24a6 6 0 0 1 0-8.49M19.07 4.93a10 10 0 0 1 0 14.14M4.93 19.07a10 10 0 0 1 0-14.14"/>'),
  rec:svgI('<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3.5" fill="currentColor" stroke="none"/>'),
  stop:svgI('<rect x="6" y="6" width="12" height="12" rx="2.5" fill="currentColor" stroke="none"/>'),
  refresh:svgI('<path d="M21 4v5h-5"/><path d="M20.1 15a8.5 8.5 0 1 1-1.9-8.9L21 9"/>'),
  zoomIn:svgI('<circle cx="11" cy="11" r="7"/><path d="M20.5 20.5l-4.5-4.5M11 8v6M8 11h6"/>'),
  zoomOut:svgI('<circle cx="11" cy="11" r="7"/><path d="M20.5 20.5l-4.5-4.5M8 11h6"/>'),
  focusNear:svgI('<path d="M12 21v-8"/><path d="M8 4l4 3 4-3v5a4 4 0 0 1-8 0z"/><path d="M12 18c-2.5 0-4-1.5-4-3.5M12 18c2.5 0 4-1.5 4-3.5"/>'),
  focusFar:svgI('<path d="M3 20l6-9 4 5 3-4 5 8z"/>'),
  autofocus:svgI('<path d="M4 8V5a1 1 0 0 1 1-1h3M16 4h3a1 1 0 0 1 1 1v3M20 16v3a1 1 0 0 1-1 1h-3M8 20H5a1 1 0 0 1-1-1v-3"/><circle cx="12" cy="12" r="3"/>'),
  power:svgI('<path d="M18.36 6.64a9 9 0 1 1-12.73 0M12 2v10"/>'),
  volOff:svgI('<path d="M11 5L6 9H3v6h3l5 4z"/><path d="M22 9l-6 6M16 9l6 6"/>'),
  presets:svgI('<rect x="3" y="4" width="7" height="7" rx="1.5"/><rect x="14" y="4" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>'),
  bolt:svgI('<path d="M13 2L4.5 13.5H12L11 22l8.5-11.5H12z"/>'),
  check:svgI('<path d="M5 12.5l4.5 4.5L19 7.5"/>'),
  pause:svgI('<path d="M9 5v14M15 5v14"/>'),
  people:svgI('<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><path d="M16 4.6a3.5 3.5 0 0 1 0 6.8M18 14a6.5 6.5 0 0 1 3.5 6"/>'),
  alert:svgI('<path d="M12 3.5L22 20.5H2z"/><path d="M12 10v4.5M12 17.6v.1"/>'),
};
document.querySelectorAll("[data-i]").forEach(e=>{e.innerHTML=ICON[e.dataset.i]||""});
const store={get(k,d){try{const v=localStorage.getItem("obsr."+k);return v===null?d:JSON.parse(v)}catch{return d}},
             set(k,v){try{localStorage.setItem("obsr."+k,JSON.stringify(v))}catch{}},
             del(k){try{localStorage.removeItem("obsr."+k)}catch{}}};
const esc=s=>String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
// Messages at the bottom (a Material 3 snackbar), one at a time. News fades after 2 s; a problem stays until it's
// dealt with: Dismiss, or Retry when the caller passes what to try again. A newer message replaces it.
let toastT;
function toast(msg,err,retry){const t=$("toast");clearTimeout(toastT);
  t.innerHTML='<span class="tm"></span>'+(err?(retry?'<button data-a="retry">Retry</button>':"")+'<button data-a="x">Dismiss</button>':"");
  t.firstChild.textContent=msg;t.className="toast show"+(err?" err":"");t.setAttribute("role",err?"alert":"status");
  t.onclick=e=>{const a=e.target.closest("[data-a]")?.dataset.a;if(!a)return;hideToast();if(a==="retry")retry()};
  if(!err)toastT=setTimeout(hideToast,2000)}
function hideToast(){clearTimeout(toastT);$("toast").className="toast"}
const fail=e=>{console.warn(e);toast(e.message||String(e),true)};
const tc=s=>(s||"00:00:00").split(".")[0];
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function buzz(ms=12){try{navigator.vibrate&&navigator.vibrate(ms)}catch{}}

let sheetClosed=null;
function sheet(html,bind){
  $("sheet").innerHTML=html;$("scrim").classList.add("show");
  const close=()=>{$("scrim").classList.remove("show");const f=sheetClosed;sheetClosed=null;f&&f()};
  $("sheet").querySelectorAll("[data-close]").forEach(b=>b.onclick=close);
  bind&&bind(close);return close}
$("scrim").addEventListener("click",e=>{if(e.target===$("scrim")&&!$("scrim").dataset.lock){$("scrim").classList.remove("show");const f=sheetClosed;sheetClosed=null;f&&f()}});
function confirmSheet(title,text,okLabel,danger,onOk){
  sheet(`<h3>${esc(title)}</h3><p>${esc(text)}</p><div class="btns"><button data-close>Cancel</button><button class="${danger?"danger":"primary"}" id="sheetOk">${esc(okLabel)}</button></div>`,
    close=>$("sheetOk").onclick=()=>{close();onOk()})}

/* ---------- layout ----------
   Phone: one tab at a time, picked in the bottom bar (S.tab). Wide (tablet or computer): the Switcher always shows and
   the other tabs share a side rail (S.rail); on a desktop-sized screen Audio leaves the rail for a strip under the
   scenes. These two queries must match the @media rules marked "wide" and "desk" in app.css. */
const WIDE=matchMedia("(min-width:700px) and (min-height:560px)"),DESK=matchMedia("(min-width:1200px) and (min-height:560px)");
function railTab(){let t=S.rail;
  if(t==="tabAudio"&&DESK.matches||t==="tabButtons"&&$("railButtons").hidden)t="tabCam";
  return t}
// is this tab on screen now? (pollers ask this, so nothing off screen keeps fetching pictures or meters)
function shown(t){if(!WIDE.matches)return S.tab===t;return t==="tabLive"||t==="tabAudio"&&DESK.matches||railTab()===t}
const curTab=()=>WIDE.matches?railTab():S.tab;  // what other phones see this one is on

/* ---------- state ---------- */
const obs=new OBS();
const S={scenes:[],program:"",preview:"",studio:false,stream:{},rec:{},stats:null,audio:[],showAllAudio:false,
  devices:[],dev:store.get("dev",""),presets:{},thumbs:{},showAllPresets:false,liveSources:new Set(),
  // Speed = share of each camera's max speed in its obs-ptz filter. 100% moves exactly like obs-ptz's own dock
  // (which asks for full speed and lets obs-ptz cap it at the max). New key: the old one defaulted to 50%.
  speed:store.get("speed2",1),collection:"",fav:new Set(),sthumbs:{},
  face:store.get("face","move"),ctrl:store.get("ctrl","buttons"),awake:store.get("awake",true),quality:store.get("quality","balanced"),tab:"tabLive",
  rail:store.get("rail","tabCam"),keys:store.get("keys",true)};  // rail: the side rail's tab on a tablet or computer, kept per device
// Opened at the PC's https address (tailscale serve, set up in the setup window)? Then wss:// to the app's server.
const SECURE=location.protocol==="https:";
// Sign-in (docs/AUTH-DESIGN.md): {user} once main.js has asked /api/session. This page is only served signed in;
// the phone reaches OBS through the app's server at /ws, which logs in to OBS for it: no OBS password here.
let ACCT=null;
// The server answers 401 once this browser's session has ended (signed out elsewhere, removed, expired): reload,
// and the server shows the sign-in page in place of the app.
const _fetch=window.fetch.bind(window);
// (Also a page opened before the PC's OBS Remote needed sign-in: it isn't signed in, so it goes there too.)
window.fetch=async(...a)=>{const r=await _fetch(...a);if(r.status===401)signedOut();return r};
function signedOut(){if(signedOut.done)return;signedOut.done=true;obs.close();
  toast(ACCT?"You've been signed out":"OBS Remote now needs you to sign in",true);
  setTimeout(()=>location.reload(),1200)}
async function signOut(){try{await fetch("/api/logout",{method:"POST",headers:{"X-OBS-Remote":"1"}})}catch{}
  signedOut.done=true;obs.close();location.reload()}
// Up to 1.17 the QR code carried OBS's password (#pw=...) and this phone kept it, with the PC's address and port.
// None of that is used now: forget it, and take an old code's #fragment out of the address bar.
["pw","host","port"].forEach(k=>store.del(k));
if(/(^|[#&])(pw|port)=/.test(location.hash))history.replaceState(null,"",location.pathname+location.search);
