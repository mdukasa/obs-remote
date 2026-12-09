// OBS Remote: the Buttons tab: OBS's dock buttons (Advanced Scene Switcher macros).
// One of the app's scripts, loaded in order by index.html; they share one global scope (see docs/HOW-IT-WORKS.md).
"use strict";
/* ---------- Buttons: OBS's dock buttons ----------
   The custom buttons docked in OBS are Advanced Scene Switcher macros with a dock Run button. obs-websocket can't
   list them, so the server on the OBS PC reads them from the scene collection file (/api/dock-buttons); a tap runs
   the macro through the plugin's own websocket request, exactly as its Run button in OBS does. The Buttons tab only
   appears when the collection has some. */
S.dock=[];
async function loadDock(){
  let list=[];
  try{const {currentSceneCollectionName:c}=await obs.call("GetSceneCollectionList");S.dockColl=c;
    const r=await fetch("/api/dock-buttons?collection="+encodeURIComponent(c),{cache:"no-store"});
    if(r.ok)list=(await r.json()).buttons||[]}catch{}
  const same=JSON.stringify(list)===JSON.stringify(S.dock);S.dock=list;
  showDockTab();
  const favWas=JSON.stringify([...S.dockFav]);await loadDockFavs();
  if(!same||favWas!==JSON.stringify([...S.dockFav])){renderDock();if(pageState.pg2==="dock")openDock()}}
/* Favourites, as on the Switcher: starred buttons are the only keys on the tab (the rest stay one tap away under
   "All buttons"). Saved in OBS (obs-websocket persistent data) per scene collection, so every phone shows the same. */
const DOCKFAVS={realm:"OBS_WEBSOCKET_DATA_REALM_PROFILE",slotName:"obs-remote.dock-favourites"};
S.dockFav=new Set();
async function loadDockFavs(){
  const r=await obs.call("GetPersistentData",DOCKFAVS).catch(()=>null);
  S.dockFavAll=r?.slotValue&&typeof r.slotValue==="object"?r.slotValue:{};
  S.dockFav=new Set(S.dockFavAll[S.dockColl]||[])}
function saveDockFavs(){S.dockFavAll={...(S.dockFavAll||{}),[S.dockColl]:S.dock.map(b=>b.macro).filter(n=>S.dockFav.has(n))};
  return obs.call("SetPersistentData",{...DOCKFAVS,slotValue:S.dockFavAll}).catch(fail)}
const dockStarred=()=>S.dock.filter(b=>S.dockFav.has(b.macro));
function renderDock(){
  const starred=dockStarred(),vis=starred.length?starred:S.dock;
  const groups=[];for(const b of vis){let g=groups.find(x=>x.name===b.group);if(!g)groups.push(g={name:b.group,items:[]});g.items.push(b)}
  // buttons outside any group sit under the tab's own heading; macro groups and shared docks get theirs
  // with favourites, an "All buttons" key closes the last grid (as "All scenes" does on the Switcher)
  const all=starred.length?`<button class="dkey all" data-all><span>All buttons</span><span class="ds">${S.dock.length} in OBS</span></button>`:"";
  $("dock").innerHTML=S.dock.length?groups.map((g,i)=>`<div class="dgroup">${g.name?`<h2><span>${esc(g.name)}</span></h2>`:i?"<h2><span>Other</span></h2>":""}
    <div class="dkeys">${g.items.map(b=>`<button class="dkey${b.paused?" paused":""}" data-macro="${esc(b.macro)}"><span>${esc(b.text)}</span><span class="ds">${b.paused?ICON.pause+"Macro paused":""}</span></button>`).join("")}${i===groups.length-1?all:""}</div></div>`).join("")
    :`<div class="empty">${obs.ready?"No dock buttons in this scene collection.":"Not connected to OBS."}</div>`;
  $("btnDockFav").innerHTML=(starred.length?ICON.starOn:ICON.star)+(starred.length?`${starred.length} favourites`:"Pick favourites");
  $("btnDockFav").hidden=S.dock.length<2}
// Runs a dock button's macro. show(state) paints its progress on whatever was tapped: "run", "ok", or "" (back to rest).
const dockBusy=new Set();
async function runDock(n,show){
  if(dockBusy.has(n))return;dockBusy.add(n);buzz(20);show("run");const t0=performance.now();
  try{await obs.call("CallVendorRequest",{vendorName:ASS,requestType:"AdvancedSceneSwitcherRunMacro",requestData:{name:n}});
    await sleep(Math.max(0,350-(performance.now()-t0)));  // long enough to see it happen
    show("ok")}
  // 600 + "No request…": the plugin is there but older than 1.33.0, which added the run-macro request
  catch(err){show("");fail(err.code!==600?err:new Error(/no request/i.test(err.message)
    ?"Advanced Scene Switcher in OBS is too old to run buttons from here: update it to 1.33 or newer"
    :"Advanced Scene Switcher isn't loaded in OBS"))}
  finally{dockBusy.delete(n)}
  setTimeout(()=>{if(!dockBusy.has(n))show("")},1600)}
$("dock").addEventListener("click",e=>{if(e.target.closest("[data-all]"))return openDock();
  const b=e.target.closest("[data-macro]");if(!b)return;
  const ds=b.querySelector(".ds"),was=ds.innerHTML,base=b.className.replace(/ (run|ok)\b/g,"");
  runDock(b.dataset.macro,st=>{b.className=base+(st?" "+st:"");ds.innerHTML=st==="run"?"Running…":st==="ok"?ICON.check+"Done":was})});
$("btnDockFav").onclick=()=>openDock();
/* Buttons page: every dock button, with search. Tap a row to run it (the page stays open, so several can be run);
   star it to make it a key on the tab. */
function openDock(){
  const nf=dockStarred().length,typed=pageState.pg2==="dock"?$("findDock")?.value||"":"";
  page("pg2","dock","Buttons",`<input class="find" id="findDock" placeholder="Find a button" autocomplete="off" aria-label="Find a button">
    <div class="list" id="dockList">${S.dock.map(b=>{const f=S.dockFav.has(b.macro),sub=b.paused?"Macro paused":b.group;
      return `<div class="srow" data-name="${esc((b.text+" "+b.group).toLowerCase())}"><button class="suse" data-run="${esc(b.macro)}"><span class="dico">${ICON.bolt}</span><span class="grow">${esc(b.text)}<small class="${b.paused?"pz":""}" data-sub="${esc(sub)}">${esc(sub)}</small></span></button><button class="star${f?" on":""}" data-star="${esc(b.macro)}" aria-label="Favourite ${esc(b.text)}" aria-pressed="${f}">${f?ICON.starOn:ICON.star}</button></div>`}).join("")}</div>
    <div class="foot">${nf?`${nf} starred: only these are keys on the Buttons tab. Saved in OBS for every phone.`:"Nothing starred: every button is a key on the Buttons tab. Star a few to keep it short. Saved in OBS for every phone."}</div>`,
  {act:nf?`<button class="act" id="clearDockFav">Clear stars</button>`:"",bind:el=>{
    const q=$("findDock");q.oninput=()=>{const s=q.value.toLowerCase();el.querySelectorAll(".srow").forEach(r=>r.hidden=!r.dataset.name.includes(s))};
    if(typed){q.value=typed;q.oninput()}
    if($("clearDockFav"))$("clearDockFav").onclick=()=>{buzz();S.dockFav.clear();saveDockFavs();renderDock();openDock()};
    $("dockList").onclick=e=>{const u=e.target.closest("[data-run]"),f=e.target.closest("[data-star]");
      if(f){buzz();const n=f.dataset.star;S.dockFav.has(n)?S.dockFav.delete(n):S.dockFav.add(n);saveDockFavs();renderDock();openDock();return}
      if(!u)return;const row=u.parentElement,sm=u.querySelector("small"),rest=sm.dataset.sub;
      runDock(u.dataset.run,st=>{row.classList.toggle("run",st==="run");row.classList.toggle("ok",st==="ok");
        sm.textContent=st==="run"?"Running…":st==="ok"?"Done":rest})}}})}
// edits in OBS reach the collection file when OBS saves it: look again while the tab is open
setInterval(()=>{if(obs.ready&&!document.hidden&&S.tab==="tabButtons")loadDock()},15000);
