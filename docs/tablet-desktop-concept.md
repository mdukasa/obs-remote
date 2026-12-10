# Tablet and desktop layout

On a phone you flip between Switcher, Camera, Audio and Buttons. On a bigger screen the Switcher never leaves:
Preview, Program and TAKE stay in view, and the other tabs become a side rail next to it. The operator can move a
camera or mute a mic without losing sight of what is on air.

| Width (and at least 560 px tall) | Layout |
|---|---|
| under 700 px | Phone: one tab at a time, picked from a floating pill tab bar. A phone on its side stays a phone (too short). |
| 700–899 px | Tablet upright: Preview, Program and TAKE across the top; scenes left, rail right. |
| 900–1199 px | Tablet sideways: Switcher left, rail right (Camera, Audio, Buttons). |
| 1200 px and up (Material "large") | Computer: rail is Camera and Buttons; the Audio mixer is a strip pinned to the bottom of the screen. At 760 px tall or more the window never scrolls: the scenes and the presets scroll on their own. |

How it's built: no new screens. The same four tab blocks are placed by CSS grid per breakpoint; the Audio block is
moved between the rail and `#mixSlot` by `applyTabs()` (`pages.js`). `shown(tab)` (`ui.js`) replaces checks of the
current tab, so the picture loop, meters and dock-button polling run only for what's on screen: with Camera in the
rail the Switcher monitors and the camera picture are fetched side by side.

On a computer: keyboard shortcuts (`keys.js`; on by default, a switch in Settings), double-click a scene to TAKE it,
right-click it for a projector, header figures (CPU, dropped frames, disk), hover states, and pop-ups as centred
dialogs.

The rail's tab is remembered per device (`obsr.rail` in local storage).
