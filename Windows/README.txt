CLOUD PRESENCE — ORIGINAL ENGINE EDITION FOR WINDOWS

Windows 10/11 x64. Game resolver v2 (December 2026). Based on the same GeForce NOW Rich Presence v3.3.5
engine as the working Mac edition.

INSTALL
1. Extract the entire ZIP, then double-click Install.cmd.
2. If requested, approve installation of Python 3.12 through the official
   Microsoft WinGet package, or install Python 3.12 x64 from python.org.
   It is needed for the ONE-TIME build only.
3. The installer downloads the pinned upstream release and dependencies,
   then builds a self-contained Windows EXE. Wait until installation finishes.
4. The app installs in your user account and adds Start Menu and desktop
   shortcuts. Open Cloud Presence as a normal app. No command prompt or
   separate Python process is needed to run it.
5. Right-click the Cloud Presence icon in the notification area (system tray).
   Select Start with Windows to start automatically after signing in.
6. Use the Discord desktop app and enable activity sharing. Open a GFN game.
   If its built-in GFN activity competes, disable the NVIDIA GeForce NOW
   entry in Discord Settings > Registered Games, or disable native Rich
   Presence in GeForce NOW settings if available. This edition deliberately
   does not modify NVIDIA DLLs or configuration files.

WHAT IT DOES
- Uses original Windows GeForce NOW window detection and pypresence engine.
- Publishes actual game name, artwork and elapsed time when a Discord
  application ID is available.
- Matches known titles locally, ignoring trademark symbols, punctuation
  and case; NieR: Automata Game of the YoRHa Edition has a verified
  offline mapping (Steam AppID 524220, upstream Discord ID).
- Unknown titles use one background Discord-name/alias lookup at a time.
  Ambiguous results are not auto-selected, and failed lookups retry with
  backoff while the game is active. No blocking Steam searches.
- Existing user data is retained when reinstalling.
- Omits the two promotional buttons.
- Does not fetch Steam credentials, launch dummy executables, simulate
  quests or display a lobby activity.
- System tray shows detected game, startup setting, Open log and Quit.
- No administrator privileges needed for the app installation itself.
- App must remain running in the tray while sharing status.
- A Python runtime is embedded inside the frozen EXE and its dependencies.
  No separately launched Python process is required in normal operation.
- The executable is not Authenticode signed. Windows may show a warning;
  review the supplied installer before running. Do not turn off security
  protections.

UNINSTALL
Quit the app, then open Uninstall Cloud Presence from the Start Menu.
The app and its shortcuts are removed; cache, logs and previous backups
are preserved. No other applications or files are altered.

VALIDATION
The patch was validated against the pinned upstream v3.3.5 source to
verify its artwork and timestamp remain and the buttons are absent.
The Python launcher syntax, ZIP contents and eight game resolver regression tests were checked, including the exact NieR title and repeated failed lookups. This is a
source-build installer; the Windows executable and live Discord
integration cannot be tested in the Linux build environment.

REFERENCES
https://github.com/KarmaDevz/GeForce-NOW-Rich-Presence/tree/v3.3.5
https://github.com/KarmaDevz/GeForce-NOW-Rich-Presence/blob/v3.3.5/src/core/presence_manager.py
https://store.steampowered.com/app/524220/NieR_Automata/
https://github.com/KarmaDevz/GeForce-NOW-Rich-Presence/blob/v3.3.5/config/games_config_merged.json
https://pyinstaller.org/en/stable/operating-mode.html
https://support.discord.com/hc/en-us/articles/7931156448919-Activity-Sharing-on-Discord-FAQ
See UPSTREAM-LICENSE.txt for original work copyright (c) 2026 KarmaDevz.
