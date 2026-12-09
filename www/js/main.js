// OBS Remote: starts the app; loaded last, once every other file has defined its parts.
// One of the app's scripts, loaded in order by index.html; they share one global scope (see docs/HOW-IT-WORKS.md).
"use strict";
/* ---------- go ---------- */
renderOutputs();renderScenes();renderAudio();renderCams();
if(!cfg.pw){setConn("err","Not connected");openConnection(true)}else connect();
shotLoop();keepAwake();
document.addEventListener("visibilitychange",()=>{if(!document.hidden&&!obs.ready&&cfg.pw){clearTimeout(retryT);retry=0;connect()}else if(!document.hidden&&obs.ready)loadAll()});
