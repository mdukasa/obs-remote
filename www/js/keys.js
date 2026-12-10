// OBS Remote: keyboard and mouse on a computer (or a tablet with a keyboard): shortcuts, double-click to TAKE,
// right-click for a projector. On by default; Settings › Keyboard shortcuts turns the keys off.
// One of the app's scripts, loaded in order by index.html; they share one global scope (see docs/HOW-IT-WORKS.md).
"use strict";
const FINE=matchMedia("(hover:hover) and (pointer:fine)");  // a mouse or trackpad, not a finger
const KEYS_HELP=[["Space","TAKE (Studio Mode)"],["1 – 9","Scene keys, in order"],["← ↑ → ↓","Move the camera (hold)"],["+  −","Zoom the camera (hold)"],["?","This list"]];
function keysSheet(){
  sheet(`<h3>Keyboard shortcuts</h3><p>${S.keys?"For when OBS Remote is open on a computer, or a tablet with a keyboard.":"Off: turn them on in Settings."}</p>
    <div class="list">${KEYS_HELP.map(([k,v])=>`<div class="row"><span class="grow">${esc(v)}</span><kbd>${esc(k)}</kbd></div>`).join("")}</div>
    <div class="btns one"><button data-close>Done</button></div>`)}
(()=>{
  const held=new Map();  // key → what it moves, while held
  const typing=e=>e.target.closest?.("input,textarea,select,[contenteditable]");
  const busy=()=>$("scrim").classList.contains("show")||document.querySelector(".page.show");
  const DIR={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]};
  const ZOOM={"+":1,"=":1,"-":-1,"_":-1};
  function steer(){  // every held arrow and zoom key together, so two arrows make a diagonal
    let x=0,y=0,z=0;for(const [k,v] of held){if(DIR[k]){x+=v[0];y+=v[1]}else z+=v}
    x=Math.sign(x);y=Math.sign(y);z=Math.sign(z);
    if(!x&&!y&&!z)return stopMove(true);
    sendMove(+(x*S.speed*capOf("pan")).toFixed(4),+(-y*S.speed*capOf("tilt")).toFixed(4),+(z*Math.max(S.speed,0.3)*capOf("zoom")).toFixed(4),0)}
  document.addEventListener("keydown",e=>{
    if(!S.keys||e.ctrlKey||e.metaKey||e.altKey||typing(e))return;
    if(e.key==="?"&&!busy()){e.preventDefault();return keysSheet()}
    if(busy()||!obs.ready)return;
    const k=e.key;
    if(k===" "){if(!S.studio||!shown("tabLive"))return;e.preventDefault();if(!e.repeat){document.activeElement?.blur?.();$("btnTake").click()}return}
    if(/^[1-9]$/.test(k)&&shown("tabLive")){const b=$("scenes").querySelectorAll("[data-scene]")[+k-1];
      if(b){e.preventDefault();if(!e.repeat)useScene(b.dataset.scene)}return}
    if((DIR[k]||ZOOM[k])&&shown("tabCam")&&curDev()){e.preventDefault();if(e.repeat||held.has(k))return;
      held.set(k,DIR[k]||ZOOM[k]);steer()}});
  document.addEventListener("keyup",e=>{if(held.delete(e.key))steer()});
  // let go of everything if the window loses the keyboard mid-move (its keyup would never come)
  const release=()=>{if(held.size){held.clear();stopMove(true)}};
  addEventListener("blur",release);document.addEventListener("visibilitychange",release);

  // mouse on the scene keys: double-click = TAKE that scene (Studio Mode), right-click = projector
  let ptr="";const P=$("scenes");
  P.addEventListener("pointerdown",e=>{ptr=e.pointerType},true);
  P.addEventListener("dblclick",e=>{const b=e.target.closest("[data-scene]");
    if(!b||ptr!=="mouse"||!S.studio||!obs.ready)return;
    // both clicks already put it in preview; requests run in order, so the transition takes this scene
    obs.call("SetCurrentPreviewScene",{sceneName:b.dataset.scene}).then(()=>obs.call("TriggerStudioModeTransition")).catch(fail)});
  P.addEventListener("contextmenu",e=>{const b=e.target.closest("[data-scene]");if(b&&ptr==="mouse")projectorSheet(b.dataset.scene)});
})();
