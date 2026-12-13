// OBS Remote: the sign-in page (docs/AUTH-DESIGN.md). The server shows it in place of any page while nobody is
// signed in on this browser, at whatever address was asked for, so signing in just reloads that address.
"use strict";
const $=id=>document.getElementById(id);
const home=()=>location.replace(location.pathname==="/login.html"?"/":location.href);
let waitT=null;
function say(text){$("err").textContent=text;$("err").hidden=!text}
// Too many tries: keep the button off, counting down, until the server will listen again
function wait(seconds,text){clearInterval(waitT);let left=seconds;
  const tick=()=>{if(left<=0){clearInterval(waitT);$("go").disabled=false;$("go").textContent="Sign in";return}
    $("go").disabled=true;$("go").textContent=`Try again in ${left>90?Math.ceil(left/60)+" min":left+" s"}`;left--};
  say(text);tick();waitT=setInterval(tick,1000)}

(async()=>{
  let s=null;try{const r=await fetch("/api/session",{cache:"no-store"});if(r.ok)s=await r.json()}catch{}
  if(s&&s.user)return home();  // signed in already
  if(s&&!s.signIn){$("form").hidden=true;
    $("lead").textContent="Sign in over OBS Remote's secure (https) address.";
    $("foot").textContent="This address isn't encrypted, so it doesn't take passwords. Ask whoever runs the OBS PC for the secure address's QR code.";return}
  // no accounts at all yet (a new install, or just updated from 1.17): say what to do, not "wrong password"
  if(s&&s.users===false){$("form").hidden=true;
    $("lead").textContent="Nobody can sign in yet.";
    $("foot").textContent="On the OBS PC, open OBS Remote from the Start menu, then Sign-in › Add a user, once for each person who controls OBS. Then reload this page.";return}
  $("user").focus()})();

$("form").onsubmit=async e=>{e.preventDefault();
  const username=$("user").value.trim(),password=$("pw").value;
  if(!username||!password)return say("Enter your username and password.");
  $("go").disabled=true;$("go").textContent="Signing in…";say("");
  let r,j={};
  try{r=await fetch("/api/login",{method:"POST",cache:"no-store",
      headers:{"X-OBS-Remote":"1","Content-Type":"application/json"},
      body:JSON.stringify({username,password,remember:$("remember").checked})});
    j=await r.json().catch(()=>({}))}
  catch{$("go").disabled=false;$("go").textContent="Sign in";return say("Can't reach the OBS PC. Is it on, and is this phone on its network?")}
  if(r.ok)return home();
  $("pw").value="";$("pw").focus();
  const after=+r.headers.get("Retry-After")||0;
  if(after)return wait(after,j.error||"Too many tries.");
  $("go").disabled=false;$("go").textContent="Sign in";
  say(j.error||`The OBS PC said ${r.status}.`)};
