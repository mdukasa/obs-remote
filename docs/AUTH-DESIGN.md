# OBS Remote — accounts & authentication design

Status: **design locked 2026-12-10**, revised the same day after a security review (§13).
**Steps 1–5 of the rollout are built** (step 5: the Sign-in section of the setup window, `setup/panel.py`
`user_op`, `tests/test_panel_users.py`; step 4: `www/login.html`, `www/js/login.js`, the app's sign-in mode,
`server.Handler.ws_login`; `tests/test_ws_login.py`). Earlier steps: `accounts.py`, the gate in `server.py`, the OBS-port rule in
`setup/core.py` + `setup/firewall.ps1`; `tests/test_accounts.py`, `tests/test_gate.py`, `tests/test_firewall.py`).
**Sign-in is always on** (decided 2026-12-13, after it ran live at MMIC on 2026-12-12). The on/off switch
(`"accounts"` in `settings.json`), the OBS-password QR code, the direct phone-to-OBS connection, the Connection page
and the nonce challenge (`/api/challenge`, `X-OBS-Remote-Key`) are all gone: one way in, and OBS's password never
leaves the PC. An `"accounts"` key left in `settings.json` by the switch is ignored. Adding a user is a setup step in
the setup window (and the console installer says so), and the sign-in page says "Nobody can sign in yet" while no
accounts exist (`/api/session` `users`), since an install updated from 1.17 has none.

Built differently from the plan, on purpose:
- **`GET /api/session`** (public) tells the sign-in page who is signed in, whether this address may sign in
  (`lan_http_login`), and whether any accounts exist yet.

Every decision is taken except the public route to the internet, which is deliberately left until
just before exposure. **No outside services at this stage** (no Cloudflare or other identity
provider): everything here works on the LAN and the existing tailnet alone.

The goal: OBS Remote should eventually be safe to reach from the internet for any authorised person.
Before any port-forward, DuckDNS or public tunnel, it needs real per-user accounts, hashed passwords,
and a login that gates everything.

---

## 1. Today

There are **no accounts and no password store**. The only credential is the **OBS WebSocket
password**:

- **OBS control:** on the LAN the phone connects straight to obs-websocket (`ws://PC:4455`); over
  Tailscale it goes through obs-remote's `/ws` proxy. Either way **OBS checks the password itself**.
- **The server's own actions** (Listen, Start OBS, Go live, self-update, peer list) are gated by a
  one-time nonce challenge (`auth.py`) proving the phone knows that same shared password.

The UI is **ungated**, the LAN listener **binds `0.0.0.0` over plain HTTP**, and there is **no
brute-force protection**. Kept as they are: the `X-OBS-Remote: 1` header on POST, the CSP and other
security headers, SHA-256-checked updates, and the flood caps.

---

## 2. The model

| Layer | Question | Mechanism |
|---|---|---|
| **App login** (new) | *Is this an authorised person?* | per-user account + session cookie |
| **OBS auth** (unchanged) | *May this connection drive OBS?* | OBS WebSocket password, checked by OBS |

The app login gates the door before OBS's own check is ever reached. **There is one role:** anyone
who logs in is a full operator (OBS control, Start OBS, Go Live with no extra confirmation, Listen,
self-update). No admin role and no read-only viewer: user management happens only on the PC (§10).

The server's own actions switch from the nonce challenge to "you hold a valid session", so **the
nonce challenge is retired**. ~~The phone still needs the OBS password to drive OBS.~~ **Changed
2026-12-10 (step 4):** the server logs in to OBS for each signed-in phone (`/ws` answers OBS's login
challenge with the password it reads on the PC), so operators only ever use their own account, OBS's
password never leaves the PC, and removing a user removes their OBS access completely.

---

## 3. Constraints

- **Standard library only**, as the whole project is. That rules out argon2 and bcrypt; §4 uses
  `hashlib.scrypt`.
- **obs-remote never terminates TLS itself.** https always comes from a proxy in front of it
  (today: `tailscale serve`).
- **Everyone logs in, LAN included.** No trusted-LAN bypass.

---

## 4. Credential store

`paths.data("users.json")`, i.e. `%LOCALAPPDATA%\OBS Remote\users.json`. One record per user:

```json
{
  "username": "imam",
  "hash": "scrypt$16384$8$5$<salt-b64>$<hash-b64>",
  "disabled": false,
  "created": 1765400000,
  "last_login": 1765400000,
  "fails": 0,
  "next_try": 0,
  "devices": ["<sha256 of a device token>", "..."]
}
```

- **Hashing:** `hashlib.scrypt` with a per-user random salt and **`n=2**14, r=8, p=5`**, one of the
  equivalent minimum settings in OWASP's Password Storage Cheat Sheet. It's chosen over the headline
  `n=2**17, p=1` because it needs 16 MiB per hash instead of 128 MiB on a PC that is also encoding a
  stream. Verified working on Python 3.12, which the installer pins (3.12.10).
- The stored string is **self-describing** (`scrypt$n$r$p$salt$hash`), so the cost can be raised
  later and an old hash is re-hashed at the user's next successful login.
- Compare with `hmac.compare_digest`. Passwords are never logged, echoed or stored except as the hash.
- The file is written atomically (temp file, then `os.replace`) under a lock file shared by the
  server and the setup window, since both write it.

---

## 5. Sessions

```
Set-Cookie: obsr_session=<token>; HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=<ttl>
```

- `token` = `secrets.token_urlsafe(32)`. The server stores only **`sha256(token)`**, so a leaked
  session file can't be replayed.
- Store: `paths.data("sessions.json")`, `{ token_hash: {username, created, last_seen} }`, persisted so
  the self-update restart doesn't sign everyone out.
- **"Remember me"**, a tick box on the login page:

  | | Cookie | Server-side expiry |
  |---|---|---|
  | **Unticked** | session cookie (no `Max-Age`) | 12 h idle |
  | **Ticked** | persistent cookie, `Max-Age` = 30 days, refreshed on use | 30 days idle |

  No session of either kind lives longer than **90 days**, however often it's used. Phones rarely
  fully close a browser, so for an unticked session it's the server's 12 h limit that actually ends it.
- Sessions are server-side so they can be ended at once: disabling a user, signing them out in the
  setup window, or changing their password ends all their sessions.
- `Secure` is set only when the request came in over https (§8); a `Secure` cookie would be dropped
  on plain HTTP.

---

## 6. The gate

One checkpoint at the top of `do_GET`/`do_POST`, before any existing routing:

```
if not listener_allows(request):  refuse                     # guard rails, §8
authed = session_user(request)                               # None, or the user record
if path in PUBLIC:                serve normally
elif authed is None:
      if navigation:              serve the login page (200, not a redirect: keeps it a PWA)
      else:                       401 JSON { "error": "Sign in" }    # APIs and /ws
else:                             serve normally
```

- **`PUBLIC`** is a tight allow-list: the login page and the files it needs, `POST /api/login`,
  `manifest.webmanifest`, and `/api/health` (liveness only). **Everything else needs a session**,
  including the control page and every `/api/*`.
- **Every phone reaches OBS through `/ws`, and `/ws` needs a session.** The proxy is opened to the LAN
  listener too (today it only answers on the tailnet listener), same-origin (`ws://<address>/ws` or
  `wss://…`). The phone's Connection settings lose the host and port fields.
- **`Origin` check, against cross-site WebSocket hijacking.** A WebSocket upgrade carries cookies but
  isn't covered by CORS, so a malicious page an operator opens could otherwise use their session to
  drive OBS. The `/ws` upgrade and every POST (login included) must carry an `Origin` whose host
  matches the request's `Host`, or get 403 (OWASP WebSocket and CSRF cheat sheets). `SameSite` and
  the `X-OBS-Remote: 1` header stay as extra layers.
- The local-only endpoints (`/api/quit`, `/api/phones`) keep their `127.0.0.1` check **on the LAN
  listener only**; on the tailnet listener everything arrives from `127.0.0.1`, so there they are
  always refused.

### 6a. Closing OBS's own port

A LAN phone that could still reach obs-websocket directly would skip the login. So once accounts are
on, a **Windows Firewall inbound rule blocks the OBS WebSocket port** from the network (the
installer adds it for whatever port OBS is set to, the uninstaller removes it). obs-websocket has no
"localhost only" setting, so the firewall is the way.

**Check before turning it on:** anything else that drives OBS from another machine (a Stream Deck or
Companion on another PC, Home Assistant, a second remote) would be cut off. It either moves to the PC
or gets a firewall exception for its own address.

**As built (step 3):**
- **A Block rule**, `OBS Remote - OBS websocket closed`, not just removing OBS Remote's allow rule: Windows makes
  its own "OBS Studio" rules the first time OBS runs, letting obs64.exe accept connections on *any* port, and only
  a Block rule beats them.
- **Exceptions** go in `settings.json` as `"obs_allow": ["192.168.1.50", ...]`. A rule can't say "everyone but",
  so the Block rule lists every other address as ranges (IPv4 and IPv6), and `OBS Remote - OBS websocket` shrinks
  to an allow rule for just the exceptions (gone when there are none).
- **When:** `apply_firewall` and `firewall_ok` read the switch themselves, so Install.bat, the setup window's
  firewall fix and its Tailscale toggle all make the right rules. A `settings.json` that can't be read closes the
  port, matching the server. Turning accounts on in the setup window (step 5) must call `apply_firewall`.
- **Before closing**, Install.bat names each other machine connected to OBS at that moment (`obs_clients`), with
  how to keep it. This PC itself is never affected, including through its own LAN address: Windows Firewall
  doesn't filter a PC talking to itself, which is also why the server's `/ws` → `127.0.0.1:4455` keeps working.
- **Uninstall** removes all three rules (`firewall.ps1 -Remove`).
- **Checked on the real firewall 2026-12-10** (spare ports, test rules built with `block_ranges` and the same
  argument split as `firewall.ps1`, the NUC as the other machine). Allow-only port: reachable. Block-everything
  port: blocked from the NUC, beside Windows' "OBS Studio" allow rules. Block-but-one port: reachable only from the
  excepted address. A second address on the same machine (the NUC's Wi-Fi) stays blocked, so an exception must name
  the address the machine really connects from. This PC reached every port, through `127.0.0.1` and through its own
  LAN address.

---

## 7. Brute-force protection

Checks on `POST /api/login`, **cheapest first**, so an attacker can't make the PC do the expensive
part for free:

1. **Per-IP rate limit:** at most 5 attempts a minute from one source IP (in memory). Over it → 429.
2. **Account waiting period** (below) → "wait N s". No hashing.
3. **Hash slot:** one scrypt at a time (about 350 ms each, measured on the MMIC PC). A request waits
   up to 2 s, then gets 503. A login flood can never take more than one core, so the stream encode
   keeps the rest.
4. Only then: the scrypt check.

**Increasing delay per account, never a hard lock.** A hard lock would let anyone who guesses a
username like "imam" lock that operator out mid-service. After 5 failures, the next attempt for that
username isn't checked until a wait has passed: 1 s, 2 s, 4 s and so on, up to 15 minutes, cleared
by a successful login. **Usernames that don't exist behave identically** (same answers, a dummy
scrypt for the same work, their counters kept in memory only), so nothing reveals which accounts
are real. A failed sign-in always takes at least 1 s, which hides the small difference in file work
between a real and an unknown username, with room for a PC that hashes slower than this one.

**Known devices skip the account delay** (OWASP's "device cookie" pattern). A successful login also
sets a long-lived `HttpOnly` `obsr_device` cookie; only its sha256 is kept, in that user's `devices`
list (newest 20). A login carrying a matching device cookie skips step 2, so someone hammering "imam"
can't stop the real imam's phone signing in. Steps 1 and 3 still apply.

The source IP is the one §8 defines for the listener; no other header is trusted.

---

## 8. Listeners and guard rails

A request is judged by **which listener it arrived on**, never by its source address: a proxy on the
PC connects from `127.0.0.1` exactly like a local program, so an address check can't tell them apart.

| Listener | Bound to | Who connects | Local-only endpoints | https | Client IP from |
|---|---|---|---|---|---|
| **LAN** | `0.0.0.0:8765` | phones on the Wi-Fi; programs on the PC | from `127.0.0.1` | no | the socket |
| **Tailnet** | `127.0.0.1:18765` | `tailscale serve` only | never | yes | the header it adds |

**Guard rails, whether accounts are on or off:**

- **The LAN listener refuses clients outside the private ranges and the PC itself**, with a one-line
  page: *"Reach OBS Remote over its https address."* This catches an accidental router port-forward
  of `8765`. It's a safety net, not the main protection: a router that rewrites forwarded traffic to
  a private source (hairpin NAT) gets past it.
- **Any future public route gets its own listener, which refuses everything while accounts are
  off.** The same applies to the tailnet listener if Tailscale Funnel is ever turned on.

---

## 9. Logging in on the LAN

The LAN listener is plain HTTP, so:

- **For now:** a client from a private range (`10/8`, `172.16/12`, `192.168/16`) may log in on the
  plain-HTTP listener, with the cookie set without `Secure`. Accepted risk: someone else on the same
  Wi-Fi could capture a password. This is the setting `lan_http_login`.
- **Later:** once there is a public https address, LAN phones use it too (one address, one QR, every
  login encrypted) and `lan_http_login` is turned off.

---

## 10. Users and first run

- **All account management is in the setup window on the PC**, which calls `accounts.py` directly.
  **It is not an HTTP endpoint**, so nothing about managing accounts is reachable over the network,
  even through a proxy on the same PC. It can add a user, set their password for them, reset it,
  disable them, and sign them out. Usernames are 1 to 32 letters, digits, dots, dashes or
  underscores, stored lower-case, so signing in ignores case.
- **Passwords are pre-set** by whoever runs the PC; there's no invite or self-enrol flow. (A user
  changing their own password is a small optional extra for later.)
- With no `users.json`, nobody can log in until the first user is created there.
- The **QR code** encodes only the URL.

**As built (step 5):** a **Sign-in** section in the setup window.
- **Users:** Add a user, Set password, Sign out everywhere, Disable / Let them sign in, Remove. These go through
  `POST /api/users` on the setup window's own server (127.0.0.1, random port, token, Host check), which calls
  `accounts.py` directly. Add and Set password open a sheet outside the part of the window that redraws every 10 s,
  with a made-up password filled in (15 letters and digits, no look-alikes) that the person running the PC passes on.
- ~~**The switch:** Turn sign-in on / off, with the firewall rolled back if Windows' prompt got No.~~ Removed
  2026-12-13 with sign-in always on: OBS's port is closed whenever setup applies the firewall. **Add the people who
  may use it** is now the setup window's last required step (it isn't *Ready* until someone can sign in).
- **Lock-out guard:** the last user who can sign in can't be disabled or removed.
- **`settings.json` is written whole** (temp file + `os.replace`): the running server reads it.
- **Phones already open** from before an update to this version: any `401` reloads the page, so they show the
  sign-in page.

---

## 11. Client changes

- A **login page** with "Remember me", and a **logout** button that ends the session on the server.
- The app (and the cached PWA shell) treats a `401` as "show the login page", not as an error.
- Every OBS connection goes through `/ws` (§6), and the server logs in to OBS (§2). The Connection page
  doesn't apply when signed in; Settings shows "Signed in as …" with Sign out instead, and a phone forgets
  an OBS password an old QR code saved.

**As built (step 4):**
- **`ws_login`:** OBS's greeting reaches the phone without its `authentication` challenge, the phone's
  Identify gets the answer added (any answer the phone sent is replaced), then the bytes pass through
  untouched. `Sec-WebSocket-Extensions` is dropped from the upgrade so those two messages are never compressed.
- **`ws_watch`:** every 30 s an open OBS connection checks its session; signed out, disabled, removed or
  expired, it's closed. The app then finds its session gone and shows the sign-in page.
- **The app** asks `GET /api/session` at start; an older server has none, which means sign-in is off. Any `401`
  reloads the page, so the server shows the sign-in page.
- **The QR code** is only the address once sign-in is on (`core.sign_in_url`); with it off it still carries
  `#pw=…` as before.
- **Checked in a real browser 2026-12-10** against the real OBS: wrong password, sign-in, the app driving OBS
  with no OBS password on the browser, Sign out, and a user disabled from outside while the app was open
  (thrown out to the sign-in page without a reload).
- `authKey()` in `www/js/obs.js` and the `/api/challenge` calls go with the nonce challenge. The
  hand-written `sha256` stays, for OBS's own login handshake on plain-HTTP pages.

---

## 12. Files

- **New:** `accounts.py` (user store, hashing, sessions, login throttling); `users.json` and
  `sessions.json` in the data folder; the login page in `www/`; a Users panel in the setup window
  (`setup/`).
- **Retired:** the nonce challenge in `auth.py` (`/api/challenge`, `X-OBS-Remote-Key`, `key_ok()`).

---

## 13. Security review, 2026-12-10

Checked against OWASP ASVS 4.0.3, OWASP's cheat sheets and NIST SP 800-63B; the fixes are in the
sections above. **Known gaps, left open by choice for now** — revisit before internet exposure:

- **No second factor.** The password is the only factor. NIST counts that as its lowest assurance
  level, and it's below the usual norm for internet-facing control of a public stream. (An
  authenticator-app code would need no outside party.)
- **Pre-set passwords are permanent, and there's no password policy.** ASVS wants admin-set passwords
  to be temporary. Whoever sets a password knows it, so the per-user record can't prove who acted.
- **Client IP behind a public proxy** must come only from the entry that proxy adds. This only
  matters once a public route exists.
- **Smaller items:** "Remember me" absolute cap of 90 days, above ASVS level 1's 30 days; no audit log
  specified; refusing everyone if `users.json` can't be read (fail closed); server timeouts; guest
  Wi-Fi sharing the PC's subnet; `__Host-` cookie prefix and HSTS; a test that every route needs a
  session.

---

## 14. Rollout

1. `accounts.py`: user store, scrypt hashing, sessions, login throttling, device cookies, with unit
   tests (in the style of `tests/test_auth.py`).
2. In `server.py`: the gate, `/ws` behind a session and opened to the LAN listener, the `Origin`
   check, and the listener guard rails (§8), all behind an `accounts` on/off switch (default off, so
   phones keep working as now until it's turned on). The guard rails apply even with accounts off.
   *(Switch removed 2026-12-13: sign-in is always on.)*
3. The installer's firewall rule for the OBS WebSocket port (§6a), applied only when accounts are on
   *(now always)*.
4. Client: login page, logout, `401` handling, OBS via `/ws`; retire the nonce challenge.
5. The Users panel in the setup window.
6. Later, when a public route is chosen: its listener (§8), and the known gaps in §13 reviewed again.
7. Only then: expose it.

The app stays usable at every step, and nothing is exposed until the whole chain is in place and
tested.
