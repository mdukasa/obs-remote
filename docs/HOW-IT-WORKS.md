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

- **Scripts in order, one global scope.** `index.html` loads `js/*.js` as plain scripts, in this order: `obs` (websocket client), `ui` (helpers, icons, settings store), `connection`, `switcher`, `youtube`, `buttons`, `audio`, `monitors`, `ptz`, `listen`, `peers`, `health`, `pages` (tabs, menu, settings), `keys` (keyboard and mouse shortcuts), `main` (starts it all). Code that runs while a file loads may only use what earlier files define; handlers and timers may use anything. `main.js` stays last. A new file needs its `<script src>` (a test checks).
- **Settings** live in the phone's local storage. Who is signed in lives on the server (an HttpOnly session cookie); the phone never has OBS's password. The setup window's QR code is just the address. Up to 1.17 it carried OBS's password as `#pw=`; `ui.js` now deletes what such a code saved.
- **Headers:** a strict Content-Security-Policy (scripts only from the server), no framing, no referrer. [Details](FIELD-NOTES.md#the-pcs-own-actions-authpy)
- **Tabs:** Switcher, Camera, Audio, Buttons. On a phone one shows at a time (the floating tab bar). On a tablet or computer (`WIDE`/`DESK` in `ui.js`, matching the `wide`/`desk` media rules in `app.css`) the Switcher always shows and the others share a side rail (`#rail`, its own tabs); at desktop size Audio moves to a strip pinned under the scenes. `shown(tab)` says what's on screen, so pollers (pictures, meters, buttons) only run for what can be seen. Concept: [tablet-desktop-concept.md](tablet-desktop-concept.md). The header has Go live and Record, the people button ([who else is connected](FIELD-NOTES.md#who-else-is-connected-wwwjspeersjs-serverpy-peers)), ⋮, and under it the [health strip](FIELD-NOTES.md#health-strip-wwwjshealthjs) when something needs attention.
- **Look:** `app.css` opens with the design tokens. Colours are named for [Material 3 colour roles](https://m3.material.io/styles/color/roles) (`--surface…`, `--primary…`, `--error…`); the broadcast colours (`--tally-pgm`, `--tally-pvw`, `--warn`) sit outside that scheme. Text sizes (`--fs-…`) and corners (`--r-…`) follow Material's type and corner scales. Use a token, never a new raw size or colour. Errors use `--error`, never the tally red. Hover, focus and press come from one shared state layer (`--sl`, an inset shadow in the content's colour; keys draw it in `.key::after`), so a component never sets its own `:active` background. Small controls get a 48 px hit area from an invisible `::before`. Buttons are fully round; the block at the end of `app.css` says which button style does which job (filled white, filled blue, tonal, outlined, text). Keys (scenes, presets, camera pad) keep small corners; TAKE and Auto switch use 12 px and dock buttons 16 px (Material's square shapes). The Speed slider is the native range input drawn from `--p`, set by `showSpeed()` in `ptz.js`. `toast(msg, err, retry)` is the snackbar: news fades after 2 s; an error stays until Dismiss, with Retry when `retry` is given. On a phone the tab bar (`nav`) floats as a pill `--navb` above the bottom edge: a deliberate departure from Material's edge-to-edge bar; `body` and the toast leave room for it. On desk at 760 px tall or more the body is a fixed-height column (the last block in app.css): `#scenes` and `#presets` scroll on their own and the window never does. The chosen tab's blue capsule is one element, `#navInd`, that `placeNavInd()` in `pages.js` slides under the tabs. The review behind this lives in the "OBS Remote: Material 3 revamp review" doc.

## The server (`server.py`)

| Call | For |
|---|---|
| `GET /api/obs`, `POST /api/obs/start` | Is OBS running; Start OBS. [Details](FIELD-NOTES.md#start-obs-from-the-phone) |
| `GET /api/youtube`, `POST /api/youtube/golive` | Broadcast ready?; Go live. [Details](FIELD-NOTES.md#going-live-on-youtube-youtubepy-youtubeps1) |
| `GET /api/listen`, `/api/listen-state` | Listen audio. [Details](FIELD-NOTES.md#listen-on-the-phone-listenpy) |
| `POST /api/hello` | Who else has the app open. |
| `GET /api/autofix`, `/api/mixer-hidden`, `/api/dock-buttons` | Frozen-camera fixer, sources hidden in OBS's mixer, ADVSS dock buttons. |
| `GET /api/version`, `POST /api/update` | Update check; self-update (refused while live). [Details](FIELD-NOTES.md#updates-github-releases) |
| `GET /api/net` | Did this phone come over Tailscale? |
| `GET /api/phones`, `POST /api/quit` | Programs on this PC only (the setup window, the installer). |
| `POST /api/login`, `POST /api/logout`, `GET /api/session` | Sign in and out; who is signed in, and whether any accounts exist yet. |
| `GET /ws` (websocket) | OBS, for a signed-in phone: the server logs in to OBS for it. |
| `GET /api/health` | Is the server up (no data). |

- **Sign-in, always** (`accounts.py`): every request needs a signed-in session except the sign-in page's own files and the setup window's local-only calls. POSTs and `/ws` also need this site's `Origin`, and POSTs `X-OBS-Remote: 1`, which a web page elsewhere can't send. Users are managed only in the setup window. [Design](AUTH-DESIGN.md)
- **Two listeners:** the LAN one on 8765, and one on `127.0.0.1:18765` for `tailscale serve` only, where local-only calls are refused and `/ws` passes through to OBS. [Details](FIELD-NOTES.md#secure-address-https-over-tailscale)
- **Guard rail:** the LAN listener refuses addresses that aren't private, the tailnet or this PC (an accidental router port-forward), before sign-in is even asked.
- **OBS only through `/ws`:** `ws_login` strips OBS's challenge from the Hello and answers it in the phone's Identify with OBS's password, read on the PC (`auth.obs_password`); `ws_watch` closes the connection within 30 s of the session ending. Setup closes OBS's own port to the network with a Block rule (`settings.json` `"obs_allow"` lists machines that may still reach it). [Design](AUTH-DESIGN.md#6a-closing-obss-own-port)
- **One OBS connection** for all the helpers. [Details](FIELD-NOTES.md#the-servers-obs-connection-obsconnpy)

## Setup and install

- **Setup window** (`setup/`): a list of checks with a button for each change, all undone by uninstall. It shows the QR codes. [Details](FIELD-NOTES.md#setup-window-setuppanelpy-setuppanelhtml)
- **Installer:** Inno Setup with Python's embeddable package, per-user, built by `.github/workflows/installer.yml` for each release. Unsigned. [Details](FIELD-NOTES.md#installer-installer)
- **Tailscale** (optional): shares the PC's LAN address with the tailnet, and can turn on the https address. [Details](FIELD-NOTES.md#secure-address-https-over-tailscale)

## Releases and tests

- `python -m unittest discover -s tests -v`; CI runs it on Windows with Python 3.8 and 3.12. [Details](FIELD-NOTES.md#tests-tests)
- `python release.py minor --prerelease`, then `python release.py --promote X.Y.Z`: checks, tests, tags, publishes with notes from `CHANGELOG.md`. Phones see the update and install it from Settings. [Details](FIELD-NOTES.md#updates-github-releases)
