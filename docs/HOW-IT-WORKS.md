# How OBS Remote works

The short version: what the parts are and how they fit. Each part's details, what was tried and why it's done that way are in [FIELD-NOTES.md](FIELD-NOTES.md); the links below go to the right section.

```
                         ┌───────────── OBS PC ─────────────────────────────────────────────────┐
phone browser ──http :8765──▶ server.py ── the page (www/), /api/ calls, its own OBS connection │
      │   (or https://<pc>.ts.net/ ──▶ tailscale serve ──▶ server.py tailnet listener ──▶ /ws ─┐)│
      │                                                                                     ▼ │
      └──────────────ws :4455─────────────────────────────▶ obs-websocket (inside OBS)        │
                                                            ├─ obs-ptz plugin ──▶ cameras     │
                                                            └─ Advanced Scene Switcher macros │
                         └────────────────────────────────────────────────────────────────────┘
```

**The phone controls OBS directly.** The page speaks obs-websocket v5 to OBS on port 4455 (on the https address, through the server's `/ws` pass-through). Scenes, TAKE, audio, cameras, buttons, stream and recording are all obs-websocket requests from the phone. The server only does what a phone can't: serve the page, run things on the PC, and remember things between phones.

## The parts

| Part | What it is |
|---|---|
| `www/` | The whole app: `index.html`, `app.css`, `js/*.js`. No build step, no downloads. |
| `server.py` | Standard-library web server on port 8765. Serves `www/`, answers `/api/` calls, starts the helpers below. |
| `obsconn.py` | The server's one connection to OBS, shared by every helper. |
| `auth.py` | One-time keys proving a phone knows OBS's password, for the server's own actions. |
| `autofix.py` | Watches NDI cameras and reselects one whose picture froze. |
| `youtube.py` (+ `youtube.ps1`) | Go live on YouTube: fills in OBS's YouTube Broadcast Setup dialog on the PC. |
| `listen.py` | Listen: streams what OBS monitors to the phone. |
| `tray.py` | The icon by the clock. |
| `paths.py` | Where logs and saved state live (`%LOCALAPPDATA%\OBS Remote`). |
| `setup/` | The setup window (`panel.py`, `panel.html`) and the checks and changes behind it (`core.py`); `qr.py` draws the QR codes. |
| `installer/` | The Windows installer (Inno Setup), built by a GitHub Action for each release. |
| `release.py` | Publishes a release. |
| `tests/` | Unit tests, HTTP tests and a browser smoke test. |

## The page (`www/`)

- **Scripts in order, one global scope.** `index.html` loads `js/*.js` as plain scripts, in this order: `obs` (websocket client), `ui` (helpers, icons, settings store), `connection`, `switcher`, `youtube`, `buttons`, `audio`, `monitors`, `ptz`, `listen`, `peers`, `health`, `pages` (tabs, menu, settings), `main` (starts it all). Code that runs while a file loads may only use what earlier files define; handlers and timers may use anything. `main.js` stays last. A new file needs its `<script src>` (a test checks).
- **Settings** live in the phone's local storage; the OBS password too. The setup window's QR code signs a phone in with `#pw=` in the address, which never reaches the server.
- **Headers:** a strict Content-Security-Policy (scripts only from the server), no framing, no referrer. [Details](FIELD-NOTES.md#the-pcs-own-actions-authpy)
- **Tabs:** Switcher, Camera, Audio, Buttons. The header has Go live and Record, the people button ([who else is connected](FIELD-NOTES.md#who-else-is-connected-wwwjspeersjs-serverpy-peers)), ⋮, and under it the [health strip](FIELD-NOTES.md#health-strip-wwwjshealthjs) when something needs attention.

## The server (`server.py`)

| Call | For |
|---|---|
| `GET /api/challenge` | A one-time nonce for the key below. |
| `GET /api/obs`, `POST /api/obs/start` | Is OBS running; Start OBS (key). [Details](FIELD-NOTES.md#start-obs-from-the-phone) |
| `GET /api/youtube`, `POST /api/youtube/golive` | Broadcast ready?; Go live (key). [Details](FIELD-NOTES.md#going-live-on-youtube-youtubepy-youtubeps1) |
| `GET /api/listen`, `/api/listen-state` | Listen audio (key). [Details](FIELD-NOTES.md#listen-on-the-phone-listenpy) |
| `POST /api/hello` | Who else has the app open (key). |
| `GET /api/autofix`, `/api/mixer-hidden`, `/api/dock-buttons` | Frozen-camera fixer, sources hidden in OBS's mixer, ADVSS dock buttons. |
| `GET /api/version`, `POST /api/update` | Update check; self-update (key, refused while live). [Details](FIELD-NOTES.md#updates-github-releases) |
| `GET /api/net` | Did this phone come over Tailscale? |
| `GET /api/phones`, `POST /api/quit` | Programs on this PC only (the setup window, the installer). |

- **The key:** actions that change something on the PC need `X-OBS-Remote-Key`, made from a one-time nonce and OBS's websocket password, so only a phone that could control OBS anyway can do them. POSTs also need `X-OBS-Remote: 1`, which a web page elsewhere can't send. [Details](FIELD-NOTES.md#the-pcs-own-actions-authpy)
- **Two listeners:** the LAN one on 8765, and one on `127.0.0.1:18765` for `tailscale serve` only, where local-only calls are refused and `/ws` passes through to OBS. [Details](FIELD-NOTES.md#secure-address-https-over-tailscale)
- **One OBS connection** for all the helpers. [Details](FIELD-NOTES.md#the-servers-obs-connection-obsconnpy)

## Setup and install

- **Setup window** (`setup/`): a list of checks with a button for each change, all undone by uninstall. It shows the QR codes. [Details](FIELD-NOTES.md#setup-window-setuppanelpy-setuppanelhtml)
- **Installer:** Inno Setup with Python's embeddable package, per-user, built by `.github/workflows/installer.yml` for each release. Unsigned. [Details](FIELD-NOTES.md#installer-installer)
- **Tailscale** (optional): shares the PC's LAN address with the tailnet, and can turn on the https address. [Details](FIELD-NOTES.md#secure-address-https-over-tailscale)

## Releases and tests

- `python -m unittest discover -s tests -v`; CI runs it on Windows with Python 3.8 and 3.12. [Details](FIELD-NOTES.md#tests-tests)
- `python release.py minor --prerelease`, then `python release.py --promote X.Y.Z`: checks, tests, tags, publishes with notes from `CHANGELOG.md`. Phones see the update and install it from Settings. [Details](FIELD-NOTES.md#updates-github-releases)
