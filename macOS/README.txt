CLOUD PRESENCE — ORIGINAL ENGINE EDITION

This is a one-time build installer for macOS, not a precompiled Mac binary.
It packages the exact upstream v3.3.5 GeForce NOW Rich Presence engine
that worked from the user's command line, with a dedicated local Discord
IPC transport. The installed app has a simple menu-bar UI.

INSTALL
1. Quit Cloud Presence v0.3 and any old GeForce NOW Rich Presence Python
   script. Remove the old .command from Login Items if it remains.
2. Extract this ZIP and double-click Install.command. No commands to type.
   It downloads the pinned source and dependencies and builds on your Mac.
   Internet, Python 3.12, and Apple's Command Line Tools are needed once.
3. Wait for "Installed successfully." It can take a few minutes.
   The installer backs up your previous Cloud Presence app and installs
   the new one in your user Applications folder. It is locally ad-hoc signed.
4. Open Cloud Presence from Applications or Spotlight. It runs in the
   menu bar, with no separate Python process or Terminal window required.
5. Add Cloud Presence.app to System Settings > General > Login Items &
   Extensions > Open at Login, if desired. Remove and re-add an old entry
   if needed; the edition now uses a different bundle identifier.
6. Open Discord and play a game in GeForce NOW. If macOS asks for access
   to window titles through System Events, that is for detecting the game.
   Detector v3.1 uses live windows first, with the upstream-compatible local log fallback.
7. If it does not work, choose Open log from the menu and share only the
   last relevant lines, redacting any personal paths if you wish.

GEFORCE NOW LAUNCH V3 (NO SANDBOX)
Quit GeForce NOW once (Command-Q), leave Discord and Cloud Presence open,
and select "Launch GeForce NOW — hide native Discord activity".
The app uses the user-tested macOS open --env command to give NVIDIA a fresh
private XDG_RUNTIME_DIR for Discord socket discovery. It does not sandbox
the client, modify apps or change the global environment. If needed, use
"Launch GeForce NOW normally" instead. The new launcher ignores zombies and
persistent helpers; active main/streaming processes still block a duplicate
redirected launch. No need to relaunch Discord or republish on game switches.
The manual command worked on the user's Mac; this integrated build still
requires live validation. IPC redirection is not an enforced security boundary.

WHAT CHANGED
- IPC worker v2: skip stale/refused Discord sockets, validate acknowledgements,
  use a fresh real helper PID on game changes, and retry a closed pipe.
  Discord is never restarted, modified or terminated by Cloud Presence.
- Original v3.3.5 detection, game database, game ID,
  artwork, update timing and timestamps are retained.
- Both promotional buttons are removed from the upstream RPC payload.
- No Steam credentials, fake executable, forced-game/quest UI or updater.
- The menu-bar shell is intentionally minimal; the original engine is used.
- No lobby status is published by this edition.
- No separate Python interpreter is needed after installation; a Python
  runtime is embedded inside the frozen application, as is standard for
  PyInstaller. The app itself must remain running to publish presence.
- An external GeForce NOW activity or Discord display policy is outside
  our app's control, so its appearance cannot be guaranteed.
- This project is independent and is not an official NVIDIA/Discord app.

SESSION DETECTION V3.1 — DECEMBER 14, 2026 (macOS compatibility fix)
- Checks all GeForce NOW game windows instead of selecting the first window.
- Uses local-first title matching on both platforms. No blocking Steam lookup.
- Preserves the observed start timestamp while matching the Discord application.
- Restores the previous working NVIDIA console.log title fallback when the game
  window is unavailable, with bounded reads and client/streamer exit guards.
  The log fallback is an estimate; if the client stays open without a detectable
  end event or streamer exit, it can retain an old title.
- Tray menu: Open local session history. The journal is saved locally and
  records estimated GFN session time (not Discord-verified playtime).
- Discord Recent Activity and Orb Quest progress are NOT fixed by this update.
  This app does not emulate local game processes or submit quest progress.
- Existing settings, app data and the macOS reconnect/microphone fixes remain.

VALIDATION
24 platform-independent tests passed (13 existing + 11 Mac fallback regressions).
Both installer patches were checked against the pinned upstream source.
Native macOS and Windows gameplay validation is still pending.

The reconnect and button-removal patches were tested against actual v3.3.5
source. Thirteen unit and simulated transport tests passed, including simulated socket fallback and real worker
subprocess lifecycle. Two Unix socket integration tests were skipped in
the restricted test environment. Python and shell syntax were checked.
The macOS binary must be built on a Mac; live Discord testing is pending.

SOURCES
https://github.com/KarmaDevz/GeForce-NOW-Rich-Presence/tree/v3.3.5
https://github.com/KarmaDevz/GeForce-NOW-Rich-Presence/blob/v3.3.5/src/core/presence_manager.py
https://github.com/discord/discord-rpc/blob/master/documentation/hard-mode.md
https://pyinstaller.org/en/stable/operating-mode.html

Original work copyright (c) 2026 KarmaDevz; see UPSTREAM-LICENSE.txt.

MICROPHONE PRIVACY REPAIR (macOS 15)
If an isolated launch crashed with termination namespace TCC, missing
NSMicrophoneUsageDescription, run RepairMicrophone.command after quitting
Cloud Presence. The repair backs up and re-signs only Cloud Presence, adds
the required usage description, and relaunches it. It does not grant
microphone access; macOS may ask whether to permit the GeForce NOW voice
chat request. Discord and GeForce NOW's app bundle are not modified.
New installations contain the usage declaration automatically.

UPDATING FROM AN OLDER BUILD
Run Install.command once to replace the old sandbox launcher. The microphone
repair alone does not install this code change. Leave Discord open.
