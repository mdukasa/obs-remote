# OBS Remote

Control OBS Studio and your PTZ cameras from a phone, tablet or computer on the same Wi-Fi. No app store, no account: it's a web page you add to your home screen.

<p align="center">
  <img src="https://raw.githubusercontent.com/mdukasa/obs-remote-assets/main/screenshots/live.png?v=1.17" width="270" alt="Switcher: preview and program pictures, TAKE, scene keys with thumbnails, Go live and Record">
  &nbsp;&nbsp;
  <img src="https://raw.githubusercontent.com/mdukasa/obs-remote-assets/main/screenshots/camera.png?v=1.17" width="270" alt="Camera: camera picture, Move and Presets, direction buttons, zoom, focus and speed">
</p>

- **Switcher:** preview and program pictures, **TAKE**, and your scenes as keys with small pictures. Red always means on air, green means preview. If OBS has [Advanced Scene Switcher](https://github.com/WarmUpTill/SceneSwitcher), **Auto switch** (left of TAKE) turns it on and off. It's blue while on, when OBS may change scenes by itself.
- **Go live and Record** sit at the top of every screen. While they run they turn into red timecodes; stopping takes a one-second hold, so a stray tap can't end the service.
- **Going live on YouTube:** if OBS is signed in to your YouTube account, **Go live** asks for the title, description, privacy and the rest of OBS's *YouTube Broadcast Setup* questions on the phone, then fills that window in on the PC for you. Your saved details in OBS stay as they are. If a broadcast is already set up in OBS (**Manage Broadcast** on the PC), or OBS uses a stream key, it just starts.
- **Camera:** pan, tilt, zoom and focus, presets with thumbnails, and an **ON AIR** tag when the camera you're moving is in the program. Swipe the picture to switch camera.
- **Audio:** mute buttons with sound meters, and **Listen** to hear OBS on the phone.
<p align="center"><img src="https://raw.githubusercontent.com/mdukasa/obs-remote-assets/main/screenshots/desktop.png" width="820" alt="On a computer: preview, program, TAKE and the scenes, the audio mixer along the bottom, and the Camera panel with move controls and presets beside them"></p>

- **Tablets and computers:** the Switcher stays on screen, with Camera, Audio and Buttons in a panel beside it. On a computer the audio mixer sits along the bottom, the camera's moves and presets show side by side, and there are keyboard shortcuts (**?** lists them).
- **Buttons:** the custom buttons you've docked in OBS with [Advanced Scene Switcher](https://github.com/WarmUpTill/SceneSwitcher) (a macro's *Dock options* with a Run button). Tap one to run it, just like in OBS. Star favourites to keep the tab short. The tab only appears when OBS has such buttons and the plugin is loaded.

<sub>Screenshots use made-up pictures, not real camera footage.</sub>

## What you need
- A Windows PC with **OBS Studio 28+**.
- Phones on the **same network** as that PC.
- For the Camera tab: the **[obs-ptz](https://github.com/glikely/obs-ptz/releases) plugin, 1.0 (beta) or newer**. The installer offers to install or update it. Everything else works without it.

## Install (about 5 minutes)
1. **Download** `OBS-Remote-Setup-….exe` from the [latest release](https://github.com/mdukasa/obs-remote/releases/latest) (*Assets*) and run it. It installs for your Windows user only (no admin needed) and brings everything it needs, Python included.
   Windows may say *Windows protected your PC*, because the installer isn't signed: click **More info** → **Run anyway**.
2. **The setup window opens** at the end (later: Start menu → **OBS Remote**). Work down its list: turn on OBS's remote control, **Allow phones** through the firewall (Windows asks for permission: click **Yes**), start OBS Remote, and **Add a user** for each person who may control OBS (you choose their password and give it to them). It can also install obs-ptz and set up Tailscale.
3. **If you use obs-ptz:** in OBS, *PTZ Controls* dock → settings → **Websocket access** = **Control**. The setup window says how many cameras phones can control, so you can see it worked.
4. **Scan the QR code** in the setup window with the phone's camera and **sign in** with that person's username and password (tick *Remember me* on their own phone). Then add the page to the home screen: on an iPhone, Safari's Share button → **Add to Home Screen** (it then opens full screen like an app); on Android, Chrome's ⋮ menu → **Add to home screen** (a shortcut that opens in Chrome, since phones only fully install apps from https pages).

<p align="center"><img src="https://raw.githubusercontent.com/mdukasa/obs-remote-assets/main/screenshots/installer.png" width="620" alt="The setup window: Ready, the QR code for phones, the phones that used it lately, and every check green"></p>

It starts by itself whenever the PC signs in. To see the QR code again, check that everything is working, or fix something, open **OBS Remote** from the Start menu (or double-click `Install.bat` again). It also lists the phones that used the app in the last hour.

**Without the installer:** download *Source code (zip)* instead, extract it somewhere permanent, and double-click `Install.bat` (it offers to install Python if needed). `Install.bat -Console` asks the same questions in a console (so do the switches below, like `-Port 8766`). If you later run the installer, it takes over from that folder.

The QR code is only the address: everyone signs in with their own account, on the local network too, and OBS's own password never leaves the PC.

Tip: give the OBS PC a **fixed IP address** in your router, so the phone's link never changes.

**Away from the venue's Wi-Fi?** The setup window can set up [Tailscale](https://tailscale.com/) (free; it installs it if needed). Then the same QR code and home-screen icon also work from anywhere, on phones with the Tailscale app signed in to the same account: set everyone up locally, and add Tailscale to a phone whenever it's needed. Setup opens Tailscale's admin page once so you can approve this PC's address (*Machine settings* → *Edit route settings* → tick it → *Save*) and turn off key expiry (*Machine settings* → *Disable key expiry*, or the PC drops off Tailscale after about 6 months); the window ticks both off by itself as soon as you do. Give the PC a fixed IP address in your router. **Stop using Tailscale** undoes it.

**Secure address (optional):** with Tailscale, the setup window can also give the PC an `https://<pc>.<tailnet>.ts.net/` address (**Turn on the secure address**; your tailnet needs *HTTPS Certificates* turned on in Tailscale's DNS settings, and the window links there). Phones with Tailscale that use its code can **keep the screen on** while the app is open, and Chrome and Edge offer **Install app**. It has its own QR code (under the main one), and each phone signs in there separately.

## Updating
A dot on the ⋮ button means a new version is out. Open ⋮ → **Settings** and tap **Update**, or **Check now** under *About*. On the OBS PC, OBS Remote's window (Start menu → **OBS Remote**) shows it too, under *OBS Remote server*, with an **Update** button. OBS keeps running and phones reload by themselves. An installed copy updates by running the new installer quietly, so Windows' Apps list shows the new version too.

## Using it
- **Scenes:** in Studio Mode, tap a scene to preview it, then **TAKE** (OBS's chosen transition). With Studio Mode off, a tap goes straight to program.
- **Scene on a screen:** hold a scene key to show that scene on one of the OBS PC's screens (or in a window), like OBS's *Fullscreen Projector*. The PC's main screen asks first, since that's normally where OBS is. A projector is closed at the PC: press Esc on it.
- **Lots of scenes?** Every scene is a key until you tap **Pick favourites** and star some. Then only starred scenes are keys, plus whatever is on air or in preview, and the last key, **All scenes**, opens the full list with search. Stars are saved in OBS, so every phone shows the same keys.
- **Go live / Record:** tap either to open the stream and recording sheet. Starting asks first; to stop, hold the button for a second.
- **Camera:** on a phone or tablet, switch between **Move** and **Presets** under the picture (a computer shows both). Hold an arrow to move; the middle **■** stops. The camera only moves while your finger is down. You can switch to a joystick in ⋮ → Settings → *Camera controls*. The controls react the moment you touch them, so to scroll the page, swipe on the picture or the space around the controls.
- **Buttons:** tap a button to run it. Every button is a key until you tap **Pick favourites** and star some; then only those are keys, and **All buttons** opens the full list, where a tap also runs one. Stars are saved in OBS, as for scenes.
- **Speed:** at 100% the app moves as fast as obs-ptz's own controls. Lower it for finer moves.
- **Presets:** tap to go there, hold to save the current position over it. **Show all** lists presets without a picture too.
- **OBS closed or crashed?** A banner says so, with a **Start OBS** button that opens OBS on the PC again. If OBS gets stuck while closing (its window has gone but it never quits), the banner says so and, after 15 seconds, **Start OBS** ends the stuck copy and starts OBS again.
- **⋮ menu:** CPU, frame rate and dropped frames, **Refresh camera** on the Camera tab, and Settings.
- **Refresh camera:** reconnects a camera whose picture froze or whose control stopped answering, e.g. after a reboot.
- **Listen:** tap **Listen** on the Audio tab to hear OBS's monitored sources on the phone, about 0.2 s late; tap again to stop. It's silent until you tap it. The 🎧 button on each source turns OBS monitoring on or off for it. Monitored sources also play on OBS's monitoring device (OBS *Settings → Audio → Advanced*), so point that at a spare output if it's the hall's speakers. The phone hears them even while the PC is muted or turned down (Windows 10 2004 or later).
- **On the OBS PC:** OBS Remote's icon sits by the clock (Windows may tuck it under the ^ arrow; drag it out to keep it in view). Green dot: connected to OBS; amber: not. Hover for how many phones are using it, click to open the setup window and QR code, right-click to start OBS, restart or stop OBS Remote, or turn on notifications when a frozen camera is fixed or an update is out.
- **On a computer:** Space = TAKE, 1–9 = the scene keys, arrow keys move the camera and + − zoom while held; **?** lists them (Settings → *Keyboard shortcuts* turns them off). Double-click a scene to take it, right-click it for a projector, right-click a preset to save over it.
- **Settings (⋮ → Settings):** *Connection* (which PC, who is signed in, and **Sign out** to hand the phone to someone else), *This phone* (picture quality, buttons or joystick), and *OBS*, which changes OBS for every phone (Studio Mode, fixing frozen cameras). Changes apply straight away.

## Frozen cameras fix themselves
Some NDI cameras sometimes freeze: OBS keeps showing the last frame and nothing reports a problem. OBS Remote's server on the OBS PC watches your PTZ cameras' NDI pictures. If one shows exactly the same frame for 20 seconds after it was moving, it re-selects the camera in the NDI source, which brings it back.
It never moves a camera or changes scenes, works with no phone open, and you can turn it off in Settings → *OBS*. Each fix is listed there and saved in `autofix.log` in `%LOCALAPPDATA%\OBS Remote`.
Details: [how auto-reconnect works](docs/FIELD-NOTES.md#auto-reconnect-of-frozen-ndi-pictures-autofixpy).

## Troubleshooting
| Problem | Fix |
|---|---|
| Page won't open on the phone | Same Wi-Fi as the PC? Open OBS Remote from the Start menu and fix anything it marks. Guest Wi-Fi often blocks this. |
| "OBS is closed on the PC" | Tap **Start OBS**. |
| "OBS is stuck closing" | Its window has gone but it never finished quitting. Tap **Start OBS**: it ends the stuck copy and starts OBS again. |
| "OBS isn't answering" | OBS is open but its WebSocket server is off. Open OBS Remote from the Start menu and turn it on, or tick it in OBS → *Tools → WebSocket Server Settings*. |
| "Nobody can sign in yet" | No accounts exist on this PC yet. On the OBS PC: Start menu → **OBS Remote** → *Sign-in* → **Add a user**. |
| Forgotten password | Whoever runs the OBS PC sets a new one: setup window → *Sign-in* → **Set password** next to their name. |
| "OBS refused OBS Remote's login on the PC" | OBS's WebSocket password was changed while OBS was running. Restart OBS (it saves its settings on exit), then reload the phone. |
| Setup says the server "didn't start" | It names the program using port 8765. Close it, or run `Install.bat -Port 8766` (the window then uses that port too). |
| "OBS has no PTZ control for this app" | Install obs-ptz 1.0 (beta) or newer and set *Websocket access* = *Control*. |
| Camera is very slow even at 100% | Its max speed in the camera's obs-ptz filter in OBS is low. |
| Camera picture frozen | Wait about 20 s for the automatic fix, or press **Refresh camera**. If it happens often, try turning off *NDI Multicast* in the camera. |
| "Couldn't go live" (YouTube) | The message says why. OBS's YouTube window may be waiting on the PC: finish it there. Nothing goes live until it's filled in. |
| No Buttons tab, or a new button is missing | Only Advanced Scene Switcher macros with *Dock options* → *Run button* show. The app reads them from OBS's saved scene collection, so a new or renamed button appears once OBS has saved it (closing and reopening OBS always does). |
| A button says Advanced Scene Switcher is too old | Running buttons from the phone needs Advanced Scene Switcher 1.33 or newer. Update the plugin in OBS; your macros are kept. |
| Camera keeps moving after the phone lost Wi-Fi | Press the middle **■** (or **Stop** next to the joystick), or recall a preset. |

## Uninstall
Windows Settings → *Apps* → **OBS Remote** → Uninstall (or, in the setup window, *More* → **Uninstall**). Without the installer: double-click `Uninstall.bat`, then delete the folder. Logs are kept in `%LOCALAPPDATA%\OBS Remote`; delete that folder too if you don't need them.

## Security
Every phone and browser signs in with its own account, on the local network too. Accounts are made, given new passwords, signed out, disabled and removed only in the setup window on the OBS PC; nothing on the network can change them. Passwords are stored only as salted scrypt hashes, wrong guesses are slowed down, and sign-in cookies can't be read by scripts. Phones never get OBS's WebSocket password: they reach OBS through OBS Remote, which logs in to OBS for them, and setup closes OBS's own port to the network (a Block rule in Windows Firewall). Updates wait while OBS is streaming or recording. The firewall only lets the local network reach the app, plus your tailnet if you chose Tailscale; don't forward these ports on your router. Details: [docs/AUTH-DESIGN.md](docs/AUTH-DESIGN.md).

## What setup changes on the PC
Each change is shown in the setup window, and the ones marked *asks first* happen only when you press its button. Uninstalling undoes them.
- **OBS:** turns on OBS's WebSocket server, keeping its port and password, or making a password if there is none (*asks first*; OBS closes and opens again). Can install or update the [obs-ptz](https://github.com/glikely/obs-ptz) plugin (*asks first*).
- **Windows Firewall:** inbound rules named *OBS Remote - …*: the app's port (8765) open only to the local network, plus your tailnet if you chose Tailscale, and OBS's WebSocket port (4455) closed to the network, since phones reach OBS through the app (*asks first*; Windows asks for permission). A machine that drives OBS directly, like a Stream Deck PC, can be let through by adding its address to `"obs_allow"` in `%LOCALAPPDATA%\OBS Remote\settings.json` and pressing **Allow phones** again.
- **Startup and Start menu:** an *OBS Remote* shortcut in each, so the app's small web server starts when you sign in.
- **Tailscale** (only if you set it up): installs Tailscale if needed, and shares this PC's own LAN address (a single address, nothing else on the network) with your tailnet. The secure address, if you turn it on, is a `tailscale serve` setting on this PC that only your tailnet can reach.
- **Files:** the program in `%LOCALAPPDATA%\Programs\OBS Remote` (or the folder you extracted), logs, settings and the accounts (`users.json`, `sessions.json`) in `%LOCALAPPDATA%\OBS Remote`.

## Privacy
OBS Remote has no accounts, analytics or tracking, and sends nothing about you or your venue anywhere. Phones talk only to the OBS PC. The OBS PC connects to the internet only:
- to **check for updates**: it asks GitHub (`api.github.com`) for this project's latest release when a phone opens the app or Settings, at most every 10 minutes; GitHub sees the PC's IP address, as with any visit to GitHub;
- when you ask it to: **Update**, **Install obs-ptz** (from GitHub), **Set up Tailscale** (winget), and the Tailscale admin page it opens in your browser.
Going live on YouTube goes through OBS's own YouTube connection. Tailscale, OBS, obs-ptz and YouTube have their own privacy policies.

## The installer isn't signed
The Windows installer (`OBS-Remote-Setup-*.exe`) is built from this repository by a [GitHub Action](.github/workflows/installer.yml) for each release, so what it installs is exactly what's in the release's source.
It isn't code-signed: SignPath Foundation's free signing for open-source projects turned down OBS Remote's application (December 2026). So Windows may say *Windows protected your PC* when you run it: click **More info**, then **Run anyway**. Updates from inside the app work the same way, without that warning.

## License
[MIT](LICENSE). Bundled: Python ([PSF License](https://docs.python.org/3/license.html)) in the installer.

How it works inside: [docs/HOW-IT-WORKS.md](docs/HOW-IT-WORKS.md) (the overview), and [docs/FIELD-NOTES.md](docs/FIELD-NOTES.md) (the details, and why it's done that way). Screenshots, full-size demo pictures and the tools that make them: [obs-remote-assets](https://github.com/mdukasa/obs-remote-assets).
