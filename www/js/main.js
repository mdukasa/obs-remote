// OBS Remote: starts the app; loaded last, once every other file has defined its parts.
// One of the app's scripts, loaded in order by index.html; they share one global scope (see docs/HOW-IT-WORKS.md).
"use strict";
/* ---------- go ---------- */
renderOutputs();renderScenes();renderAudio();renderCams();
shotLoop();keepAwake();
(async()=>{
  // who is signed in (the server only serves this page signed in; a 401 anywhere goes to the sign-in page)
  try{const r=await fetch("/api/session",{cache:"no-store"});if(r.ok){const s=await r.json();if(!s.user)return signedOut();ACCT={user:s.user}}}catch{}
  connect()})();
document.addEventListener("visibilitychange",()=>{if(!document.hidden&&!obs.ready){clearTimeout(retryT);retry=0;connect()}else if(!document.hidden&&obs.ready)loadAll()});
