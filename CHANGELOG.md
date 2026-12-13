# Changelog

What changed in each release of OBS Remote, newest first. `release.py` publishes the top section as the
release notes (the phone's Update prompt shows them), so write it for the people using the app.

## Unreleased

## 1.18.1 (2026-12-13)

**Update from the PC**
- OBS Remote's window on the PC (Start menu › OBS Remote) now says when a new version is out, under *OBS Remote server*, with an **Update** button. It updates the same way as the app's Settings › Update: OBS keeps running, and the update waits while OBS is streaming or recording. The window closes for a moment and opens again by itself.
- The tray icon's "new version" notice now opens that window when you click it.

## 1.18.0 (2026-12-13)

**Before you update: add your users on the OBS PC.** From this version everyone signs in with their own account, and nobody can until at least one exists. Right after updating, open OBS Remote from the Start menu on the OBS PC, go to **Sign-in**, and **Add a user** for each person who controls OBS. Until then, phones show "Nobody can sign in yet".

**Sign-in with your own account**
- Every phone and browser signs in with a username and password, on the venue's Wi-Fi too. Tick **Remember me** on your own phone and it stays signed in for 30 days from your last use; without it, until the browser closes or 12 hours of not using it.
- Accounts are managed only on the OBS PC, in OBS Remote's window under **Sign-in**: add someone (it suggests an easy-to-read password), set a new password, sign them out everywhere, disable them, or remove them. Someone disabled or removed is thrown out at once, even mid-service.
- Settings › *Connection* shows who is signed in, with **Sign out** to hand the phone to someone else.
- Wrong passwords are slowed down, more each time, so guessing doesn't work. A phone you've signed in on before isn't held up by someone else's wrong guesses.

**OBS's password stays on the PC**
- The QR code is now just the address. It no longer contains OBS's WebSocket password, so it's safe to put on a wall.
- Phones reach OBS through OBS Remote, which logs in to OBS for them, and setup closes OBS's own port to the network. Re-run **Allow phones** in the setup window if it asks (Windows asks for permission: click Yes). A Stream Deck PC or Companion that drives OBS directly can be let through: see the README.
- The Connection page for typing in the PC's address and OBS's password is gone, and phones forget the password an old QR code saved on them.

## 1.17.0 (2026-12-10)

**Tablet and computer layout**
- On a tablet or a computer, the Switcher (Preview, Program, TAKE and the scenes) stays on screen. Camera, Audio and Buttons share a panel beside it with its own tabs, in place of the bottom bar. Each device remembers which of those tabs it was on.
- On a computer-sized screen the audio mixer sits along the bottom and never leaves the screen, and the header shows CPU, dropped frames and free disk space.
- Keyboard shortcuts: Space = TAKE, 1–9 = the scene keys in order, arrow keys move the camera and + − zoom it while held, ? lists them. On by default; Settings › **Keyboard shortcuts** turns them off.
- On a computer-sized screen the Camera panel shows the move controls and the presets side by side, like the PTZ dock in OBS, with no Move | Presets switch. Only the presets scroll; the picture and controls stay put.
- With a mouse: double-click a scene to take it, right-click it for a projector; right-click a preset to save the camera's position over it.
- Pop-ups open in the middle of the screen instead of sliding up from the bottom, and Settings opens as a two-column window over the app (click beside it, or press Esc, to close it).
- Scrollbars are dark, to match the app.

**A cleaner look everywhere (Material Design 3)**
- Laid out to Material Design 3. The tablet and computer panel has proper tabs: each icon beside its word, the chosen one coloured with a line under it, and the tabs stay put while the panel scrolls. Pop-ups have rounder corners and their buttons on the right. The computer layout starts at 1200 px wide. On a big touch tablet, the compact camera buttons stay large enough for a finger.
- Text sizes and corner roundness follow Material Design 3's scales, so the same kind of thing looks the same everywhere. Body text is a touch larger, and page and pop-up titles are bigger. Connection and camera problems, and errors, now show in their own pink-red, kept apart from the red that means on air.
- Every button reacts the same way: a light wash when a mouse is over it, a slightly stronger one while pressed or chosen with the keyboard. Small controls (⋮, back, headphones, mute, Show all) take a tap a little outside their edge, so they're easier to hit. Settings switches are bigger, and the knob grows while you press it. The ⋮ menu has taller rows and bigger icons.
- Buttons are fully round, and each kind has one job: white for the main action (TAKE, the confirming button), blue for a switch that's on, a soft blue for a row's headphones or Auto focus when on, an outline for Go live and Record, and plain blue words for Cancel, Done and Show all. TAKE and Auto switch, scene and preset keys, and the camera pad keep a squarer shape; the Buttons tab's buttons sit in between, with softly rounded corners and their names centred. Two-way choices (Move | Presets, Settings options) are round with the chosen one in blue. The Speed slider is a thicker bar with a thin handle, and shows its value above your finger while you drag.
- Problems no longer vanish after 4 seconds: a message saying something went wrong stays until you tap Dismiss, and offers Retry where trying again makes sense (Start OBS, Update, refreshing a camera, Listen). Other messages show light on dark for 2 seconds and never block a tap. Phone pop-ups have the same round corners as on a computer.
- On a phone the tab bar floats as a rounded pill above the bottom edge, clear of the screen's rounded corners and the gesture bar; the page scrolls behind it. The chosen tab is a blue capsule round both its icon and its name, and it slides across to the tab you tap, as the camera names do.
- On a computer screen at least 760 px tall the window itself no longer scrolls: the scenes scroll in their own area between TAKE and the mixer, as the presets do in the side panel.

**Fewer false alarms**
- "OBS missing frames" now only warns while streaming or recording, and only above 5% (red above 15%): an idle OBS misses a few frames anyway.

## 1.16.0 (2026-12-09)

**Secure address over Tailscale**
- The setup window can give the OBS PC an https address for phones with Tailscale (Tailscale card: **Turn on the secure address**). Its QR code is under the main one.
- On that address the app can keep the phone's screen on while it's open (Settings, This phone, **Keep the screen on**), and Chrome and Edge offer **Install app**.
- The OBS PC now talks to OBS over a single connection instead of three or four.

**Know when something's wrong**
- A warning strip under the header when OBS drops or skips frames, the PC is overloaded or the recording disk is nearly full. Tap it for what to do. Nothing shows while all is well.
- See who else has OBS Remote open: a people button next to ⋮ shows how many, and which tab each is on. Give this phone a name in Settings.

**Smaller changes**
- The phone's own bars now match the app's colour.
- Going live shows a moving bar while OBS sets up the broadcast.
- Updates now check the downloaded installer against the checksum GitHub publishes, and won't run it if it doesn't match.

**Also in this update** (from 1.15.0, a test release)
- Listen, Start OBS, Go live and Update now prove the phone knows OBS's password with a one-time code, so a request someone sees on the Wi-Fi can't be used again. Phones that still show the old page are asked to reload once.
- Update waits while OBS is streaming or recording.
- The app page tells browsers not to run anything but its own code, and not to show it inside another site.

## 1.15.0 (2026-12-09)

**Safer on the network**
- Listen, Start OBS, Go live and Update now prove the phone knows OBS's password with a one-time code, so a request someone sees on the Wi-Fi can't be used again. Phones that still show the old page are asked to reload once.
- Update waits while OBS is streaming or recording.
- The app page tells browsers not to run anything but its own code, and not to show it inside another site.

## 1.14.3 (2026-12-06)

**Listen is easier to hit.** On the Audio tab, Listen is now a big full-width bar at the top. It tells you what you'll hear (for example "Plays Lectern mic"). While it's playing, the bar turns blue and has a stop button. If nothing is monitored yet, it says so before you tap. The separate "Playing…" banner is gone, because the bar shows that now.

## 1.14.2 (2026-12-06)

**Listen works while the PC is muted**
- Listen now records the sound OBS itself plays, before Windows' volume and mute. Muting the OBS PC or turning it down no longer silences the phone.
- The phone hears only OBS now, not other sounds Windows plays on the same device.
- Windows before Windows 10 version 2004 can't do this and keeps the old way, which the PC's mute still silences.

## 1.14.1 (2026-12-06)

**Buttons tab only when it can work**
- The Buttons tab now shows only while Advanced Scene Switcher is loaded in OBS. Before, a scene collection saved before the plugin was removed could still bring the tab up, and its buttons couldn't run.
- If the plugin goes away while you're on the Buttons tab, the app takes you back to the Switcher.

## 1.14.0 (2026-12-06)

**Auto switch next to TAKE**
- Advanced Scene Switcher's on/off switch has moved out of the ⋮ menu and onto the Switcher tab, to the left of TAKE. It reads *Auto switch* with **On** or **Off** underneath, and turns blue while it's on, when OBS may change scenes by itself.
- It also shows outside Studio Mode, where it sits alone under Program. Turning it on while you're live still asks first.
- The CUT button is gone. TAKE uses OBS's chosen transition, as before.

**Dock buttons on an older Advanced Scene Switcher**
- Running dock buttons from the phone needs Advanced Scene Switcher 1.33 or newer. With an older version, a button now says the plugin is too old and needs updating, instead of saying it isn't loaded. Buttons run whether the scene switcher is on or off.

## 1.13.2 (2026-12-04)

**Show a scene on a screen**
- Hold a scene key on the Switcher to show that scene on one of the OBS PC's screens, or in a window, like OBS's *Fullscreen Projector*. Screens are listed by name, left to right.
- The PC's main screen asks first, since that's normally where OBS is. Close a projector at the PC by pressing Esc on it.

**Live and record timers in step with OBS**
- The timers in the header and the stream sheet used to trail OBS's own counter by a second or two. They now match it.

**Fixes**
- Dock buttons inside an Advanced Scene Switcher macro group now show under the group's heading.
- The README and the technical notes are brought up to date.

## 1.13.1 (2026-12-04)

**Camera controls respond straight away**
- The direction buttons, zoom and focus now move the camera the moment you touch them. Before, a touch waited briefly in case you were scrolling the page.
- A finger that drifts a little while you hold a button no longer stops the camera mid-move. It keeps moving until you let go.
- The joystick steers from wherever you touch it, outer ring included.
- To scroll the Camera tab, swipe on the picture, the Speed bar or the space around the controls.

## 1.13.0 (2026-12-04)

**New: a Buttons tab for your OBS dock buttons**
- The custom buttons you've docked in OBS with Advanced Scene Switcher (a macro's *Dock options* with a Run button) now appear on the phone, on a fourth tab called **Buttons**.
- Tap one to run it, just like pressing it in OBS. The button shows *Running…* and then *Done*.
- **Favourites**, as on the Switcher: star the buttons you use most and the tab shows only those, with **All buttons** for the rest. Favourites are saved in OBS, so every phone sees the same ones.
- Buttons keep OBS's order. Macro groups and shared docks become headings, and a paused macro is marked.
- The tab only appears when OBS has dock buttons, so nothing changes for anyone who doesn't use them.

## 1.12.1 (2026-11-25)

**The setup window gets the new look**
- The setup window on the OBS PC (Start menu → **OBS Remote**) now looks like the 1.12 phone app.
- While setting up, the next step is highlighted and is the only one with a white button, so it's clear what to press.
- Checks sit in grouped lists (Phones, Status, Optional), each still marked ✓, ! or ×.
- Confirmations open inside the window, titled with the action.
- The phone app hasn't changed.

## 1.12.0 (2026-11-25)

**A redesigned phone app**
- Three tabs: Switcher, Camera, Audio. Red now only means on air.
- **Go live** and **Record** sit at the top of every tab. Stopping takes a one-second hold.
- Scenes are keys with small pictures, next to a new **CUT** button. Lots of scenes? Star your favourites.
- Camera: **Move** and **Presets** share the space under the picture.
- **Start OBS** now also rescues an OBS stuck closing.
- Hidden scenes no longer apply: every scene shows until you star some.

**Details**
- Preview, program, CUT and TAKE stay pinned while the scenes scroll. Scene pictures refresh while the Switcher is open and when you tap a scene.
- Favourite stars are saved in OBS for every phone, per scene collection. With none starred, every scene is a key; with some, **All scenes** opens the full list with search.
- Go live and Record turn into red timecodes while running. Tapping either opens one sheet: starting asks first (YouTube questions as before), stopping is a one-second hold.
- Camera: the picture stays pinned, swipe it to change camera (the name pill follows your finger), and focus and speed stay at the bottom. Scrolling over the controls still never moves a camera.
- Audio tab: meters, mute, monitoring and **Listen**.
- The ⋮ menu has CPU, frame rate and dropped frames, the Advanced Scene Switcher switch (only when OBS has the plugin), **Refresh camera** and Settings.
- Settings is now a full page in three parts: Connection, This phone (picture, buttons or joystick) and OBS (Studio Mode, frozen-camera fix). Changes apply straight away.
- Removed from Settings: hiding scenes (use favourites), the show-audio and show-scene-switcher switches, and camera names and pictures. Cameras show their OBS names; names and pictures saved by earlier versions still work.
- If OBS's window has gone but it never finishes quitting, the app says *OBS is stuck closing*. After 15 seconds **Start OBS** ends the stuck copy and starts OBS again. A working OBS is never ended.

## 1.11.3 (2026-11-23)

**A fresher setup window**
- Icons throughout the setup window, in the same style as the phone app: each check has an icon with a small ✓, ! or × badge, and every button shows what it does.
- The phone QR code now has the OBS Remote icon in the middle and is shown a little larger. It scans as reliably as before.
- Opening OBS Remote from the Start menu after an update always shows the updated window.

## 1.11.2 (2026-11-23)

**Fix: the setup window didn't open on some PCs**
- On PCs with MSEdgeRedirect (or another tool that takes over Microsoft Edge), the setup window, the Start menu entry and the tray icon's Open did nothing. They now open in your default browser (as an app window in Chrome, Edge, Brave or Vivaldi, otherwise as a normal tab), and only use Edge when it starts normally.

## 1.11.1 (2026-11-23)

**An icon by the clock on the OBS PC**
- OBS Remote now shows its icon in the notification area (Windows may tuck it under the ^ arrow: drag it out to keep it in view). A **green** dot means it's connected to OBS, **amber** means it isn't.
- Hover to see how many phones are using it. Click to open the setup window with the QR code. Right-click to start OBS, restart or stop OBS Remote, or turn on notifications when a frozen camera is fixed or an update is out (off unless you tick it).
- Setup and the installer now stop OBS Remote cleanly, so no dead icon is left behind.

## 1.11.0 (2026-11-23)

**New setup window and a proper Windows installer**
- **OBS-Remote-Setup-1.11.0.exe** (below, under *Assets*): installs for your Windows user, no admin needed, Python included. Run it on a PC that already has OBS Remote and it takes over from the old folder. Windows may say *Windows protected your PC* because the installer isn't signed yet: *More info* → *Run anyway*.
- **Setup window** (Start menu → **OBS Remote**): checks everything live, with a button for each step, shows the phone QR code and which phones used the app lately. It confirms obs-ptz answers phones, and never closes OBS while it's streaming or recording.
- Installed copies update from the phone's **Update** button by running the new installer quietly, and uninstall from Windows' Apps list.
- `Phone address.html`, which held the OBS password, is gone: open OBS Remote from the Start menu to see the code. Logs and settings now live in `%LOCALAPPDATA%\OBS Remote`.
- Prefer the old way? *Source code (zip)* + `Install.bat` still works; `Install.bat -Console` runs setup in the console.

## 1.10.2 (2026-11-23)

**Small fix**
- The app no longer says **via Tailscale** when it's opened in a browser on the OBS PC itself, using the PC's own network address. It now only says so when the phone really is coming in over Tailscale.

## 1.10.1 (2026-11-23)

**Tailscale setup: two safety checks**
- **Key expiry.** Tailscale signs a PC out after about six months unless key expiry is turned off for it. Setup now shows the date and, on the same visit to Tailscale's admin page as approving the address, asks you to click *Machine settings › Disable key expiry*. It carries on by itself once it's off.
- **Two PCs with the same address.** If another device on your tailnet already shares this PC's address (for example another venue's OBS PC with the same IP), setup says which one and doesn't compete with it. Give one of them a different fixed IP in its router.
- **Shared tailnets.** Tailscale doesn't pass on a PC's shared address to other tailnets it's shared with, so `Phone address.html` keeps a folded-away Tailscale code for those phones.

## 1.10.0 (2026-11-22)

**One QR code, at the venue and away from it**
- **With Tailscale, the normal code now works from anywhere.** Set everyone up with the local QR code. When a phone later gets the Tailscale app (signed in to the same account), the same home-screen icon and saved login work away from the venue too. No second code, no re-setup.
- **Setup walks you through Tailscale's one-time approval.** It opens this PC's page in the Tailscale admin console (*Machine settings › Edit route settings ›* tick the address › *Save*) and carries on by itself as soon as you approve.
- **The app shows how it's connected.** The header says **OBS · via Tailscale** when the phone is coming in over Tailscale.
- Give the OBS PC a fixed IP address in your router: the code and the Tailscale route both use it.

## 1.9.1 (2026-11-22)

**Going live on YouTube: two fixes**
- **A broadcast already set up in OBS is used.** If someone created a broadcast or picked a scheduled one with **Manage Broadcast** on the PC, **Start stream** just asks "Start the stream?" and goes live to it. No form, and no new broadcast.
- **Your saved broadcast details stay as they are.** The phone's answers only fill in OBS's window for that one broadcast. The title, description and other details saved in OBS are put back afterwards, and *Remember these settings* is left alone.

## 1.9.0 (2026-11-22)

**Go live on YouTube from the phone**

When OBS is signed in to a YouTube account, it won't stream until someone fills in its *YouTube Broadcast Setup* window on the PC. Now the phone does it:
- **Start stream** asks OBS's questions on the phone: title, description, privacy, category, latency, made for kids, and DVR. They start from OBS's remembered settings.
- **Go live** fills in OBS's window on the PC and clicks *Create broadcast and start streaming* for you.
- If OBS's *No Broadcast Configured* message is already open on the PC, it's taken care of too.
- It's careful: if OBS shows a different privacy, category or latency than you chose, nothing goes live and the phone tells you to finish on the PC. YouTube's own errors are shown on the phone.
- Setups that use a stream key are unchanged: **Start stream** just starts.

Works with OBS on Windows. It uses Windows' built-in accessibility controls, so there's nothing extra to install. Each attempt is noted in `youtube.log` in the app folder.

## 1.8.3 (2026-11-22)

**New look**
- One set of line icons across the whole app, replacing the old emoji and text symbols: settings, TAKE, stream and record, mute, zoom, focus, speed, stop, refresh, Start OBS and the bottom tabs.
- Focus buttons read **Near**, **Auto on/off** and **Far**. The others are now **Stop moving** and **Refresh camera**.
- The auto scene switching toggle is now called **Advanced scene switcher**, after the plugin it controls.

**Camera tab**
- It's clearer that you can swipe between cameras. The camera names double as the page indicator, with a highlight that slides to the camera shown. Arrows on the picture fade back after a few seconds.
- Fixed swiping between cameras, which had stopped working.

**Home screen**
- Proper app icons for iPhones and Android, plus a web app manifest and service worker, so the app installs properly wherever the browser allows it.
- The README explains how to add the app to the home screen. Phones only fully install apps from https pages; on the plain http address, Android makes a shortcut instead.

## 1.8.2 (2026-11-22)

- Listen is now always in the Audio section: no need to turn it on in Settings first. It stays silent until you tap it.

## 1.8.1 (2026-11-22)

- Muted sources now show their sound level in grey, like OBS's own mixer, so you can see a muted mic is picking up sound.

## 1.8.0 (2026-11-22)

- One scan: the installer's QR code now also signs the phone in to OBS. No password to type.
- OBS closed or crashed? The app says so within seconds, with a **Start OBS** button.
- Easier setup: it can turn on OBS's WebSocket server, install or update obs-ptz, and optionally set up Tailscale for phones away from the Wi-Fi. Its output is shorter, and it says exactly why if something goes wrong.
- Fixed: another program on the same port could silently take the app's traffic.

To get the one-scan QR code and the Tailscale option, run Install.bat again after updating.

## 1.7.0 (2026-11-22)

- New, optional: listen to OBS on your phone. Turn on Settings > Live tab > Listen on this phone, then tap Listen in the Audio section. You hear the sources OBS monitors, about 0.2 s late. The headphone button on each source turns OBS monitoring on or off for it.
- Monitored sources also play on OBS's monitoring device (OBS Settings > Audio > Advanced). If that's the hall's speakers, choose a spare output there first.

## 1.6.2 (2026-11-22)

- Fixed: audio meters stop moving after OBS has been running for a while. The app no longer changes its OBS subscription when a phone locks or switches tab, which confused OBS's websocket server.
- If the meters are already dead, restart OBS once after updating.

## 1.6.1 (2026-11-22)

- Shorter README with pictures of the app and the installer.
- Downloads are a little smaller: repo-only files are left out of the release ZIP.
- No changes to the app itself.

## 1.6.0 (2026-11-22)

- The Camera tab now has direction buttons: hold an arrow to move (the corner arrows go diagonally, the middle button stops). Prefer the joystick? Settings > Cameras > Controls.
- Camera speed now matches obs-ptz: the Speed slider starts at 100%, where the app moves exactly as fast as obs-ptz's own controls in OBS. Lower it for finer moves.
- The joystick's speed rises more gently and diagonals are much easier to hit.
- You can scroll to the presets by swiping over the controls and the Speed slider. A scroll no longer moves the camera or changes the speed; the slider only changes with a sideways drag.
- New "Check for updates" button in Settings.
- Fixed: the camera picture could go black after pressing Save & connect in Settings.

## 1.5.2 (2026-11-22)

- The list of automatic camera fixes in Settings now survives restarts and updates (it is reloaded from autofix.log).
- Settings > Cameras explains what automatic reconnecting does, and the README has a full section on how it decides and what it never does.
- The README's install steps now download the latest release instead of the development copy.

## 1.5.1 (2026-11-21)

- Swiping between cameras is smoother: the picture follows your finger and the next camera's name peeks in from the side. Let go past a quarter of the width, or flick, to switch; a shorter swipe springs back.
- Swiping now works with a mouse or pen too, and a slow swipe counts.
- Fixed: swiping to a camera that isn't connected kept showing the previous camera's picture, sometimes with a broken-image icon.
- Audio sources hidden in OBS's Audio Mixer (right-click > Hide) are now hidden in the app too.
- New switch in Settings > Live tab to hide the whole Audio section.

## 1.5.0 (2026-11-21)

- The camera picture stays in view while you scroll, on both the Camera and Live tabs, so you can watch it while choosing presets or scenes.
- Swipe the camera picture left or right to switch to the next or previous camera.
- The ON AIR banner is now a small red LIVE tag on the camera picture.
- New Auto scene switching switch on the Live tab, for OBS PCs with the Advanced Scene Switcher plugin.
- Settings is now grouped into Connection, Live tab and Cameras, with icons and on/off switches. Picture quality has moved into Connection.
- Settings has a Studio Mode switch that turns OBS's Studio Mode on or off. It replaces "Tap to go live".
- New phones now start on the Balanced picture quality (10 fps).

## 1.4.0 (2026-11-21)

Frozen camera pictures now fix themselves: if an NDI camera's picture stops changing for about 20 seconds, OBS Remote reconnects it automatically. You can turn this off in Settings, where recent fixes are listed.

## 1.3.0 (2026-11-21)

Friendlier setup window: clear step-by-step checks, and a QR code to scan with your phone instead of typing the address. The code is also saved in 'Phone address.html' next to Install.bat.
To see the new setup window, run Install.bat again after updating.

## 1.2.0 (2026-11-21)

Updates now come from GitHub Releases, and this prompt shows what's new.
Also in 1.1.x: Refresh Camera button (reconnects a frozen picture and the PTZ link), Stop Moving button, Home button removed, update button in Settings.
