# Cloud Presence

Game-only Discord Rich Presence for GeForce NOW on macOS and Windows, with one-time installers and no promotional buttons.

Cloud Presence packages the original GeForce NOW Rich Presence v3.3.5 engine into a normal desktop tray application. It tracks the game you actually stream and publishes its name, artwork and elapsed time through Discord RPC, without the two promotional links.

## Downloads

| Edition | Installer archive | Build requirements | Status |
| --- | --- | --- | --- |
| macOS | [CloudPresenceMac-Original.zip](downloads/CloudPresenceMac-Original.zip) | Intel or Apple Silicon Mac, Python 3.12, Apple Command Line Tools | IPC worker v2 + experimental GeForce NOW isolation; live Mac testing pending |
| Windows | [CloudPresenceWindows.zip](downloads/CloudPresenceWindows.zip) | Windows 10/11 x64, Python 3.12 | Source/package validated; live Windows testing pending |

These are **source-build installers**, not already compiled binaries. Internet access is required for the one-time build. After installation, the packaged application includes its Python runtime; no separate Python process or command-line window is needed during normal use.

## macOS reconnect update

The macOS IPC worker v2 addresses the reported connection-refused and closed-pipe errors. It tries available local Discord sockets, validates the handshake and activity acknowledgement, and creates a fresh real helper PID for each game session. It automatically replaces the helper after disconnection without restarting Discord. Game detection, artwork, timestamps, and the menu-bar interface are unchanged. Seven tests passed (including real subprocess lifecycle and simulated socket fallback, fragmented frames and acknowledgements); two real Unix-socket tests were skipped because the test environment blocks sockets. Live macOS/Discord testing remains necessary. Quit only Cloud Presence before reinstalling; Discord may stay open. Windows is unchanged.

## macOS 15 microphone privacy repair

Two user-provided crash reports show TCC terminating GeForce NOW because the
responsible app Cloud Presence lacks NSMicrophoneUsageDescription. The installer
now adds this usage declaration before signing. Existing installations can run
`RepairMicrophone.command` in the ZIP after quitting Cloud Presence. This backs
up and re-signs Cloud Presence, without granting microphone access or changing
Discord or NVIDIA. Actual isolated streaming still requires live validation.

## GeForce NOW stale-process fix (isolation v2)

Exited or zombie processes no longer prevent an isolated launch. Cloud Presence
reaps its launched child when it exits; if a live process still blocks launch,
the warning and log identify its name and PID. Update once with Install.command.
The microphone repair alone does not install this code change.

## Optional macOS native-activity isolation

If GeForce NOW continues creating its own Discord activity even after disabling
registered-game detection, quit GeForce NOW once, leave Discord open, and select
**Launch GeForce NOW — hide native Discord activity (experimental)** from the
Cloud Presence menu. The launcher uses the legacy macOS sandbox-exec utility
to deny outbound connections only to the existing and numbered local Discord
IPC socket paths. It verifies that a live Discord socket is reachable normally
but blocked under the policy before launching. No administrator privileges,
app bundle edits, system-wide network restrictions, or Discord restarts are
needed. This is experimental: child-process inheritance, app startup, actual
NVIDIA activity suppression, and streaming on macOS remain to be verified.
If it fails, quit GeForce NOW and open the original app normally. The normal
launch is unaffected. Keep using the isolated menu launch whenever starting
a new GeForce NOW app session, not for individual game switches.

Eight isolation unit tests passed. All fifteen available tests pass;
two real Unix socket tests are skipped due to restrictions in the test environment.

## Installation

### macOS

1. Extract the macOS ZIP.
2. Quit any previous Cloud Presence or original Rich Presence instance.
3. Double-click `Install.command` and let it finish.
4. Open **Cloud Presence** from your user Applications folder or Spotlight.
5. To auto-launch, add Cloud Presence in **System Settings → General → Login Items & Extensions**.
6. Open Discord desktop and start a GeForce NOW game.

[Detailed macOS instructions](macOS/README.txt)

### Windows

1. Extract the Windows ZIP.
2. Close any previous Rich Presence app.
3. Double-click `Install.cmd`. If Python is missing, the installer offers to install the official Python 3.12 package.
4. Launch **Cloud Presence** from the Start Menu or desktop shortcut.
5. Right-click the system tray icon, then select **Start with Windows** if desired.
6. Open Discord desktop and start a GeForce NOW game.

[Detailed Windows instructions](Windows/README.txt)

## Features

- Automatic game detection using the original platform-specific engine
- Game name, artwork and elapsed playtime
- No promotional Rich Presence buttons
- Native app launch and tray controls; optional start at login
- No Steam credential collection, fake game processes, quest simulation or lobby activity
- Local logs for troubleshooting

Discord controls the final rendering of activity and may prioritize GeForce NOW's separate native activity. If needed, disable only NVIDIA GeForce NOW under Discord **Registered Games** while leaving global activity sharing enabled.

## Repository layout

- `macOS/` — macOS installer, launcher and upstream patch
- `Windows/` — Windows installer, launcher, icon, uninstaller and upstream patch
- `downloads/` — downloadable ZIPs and SHA-256 checksums

## Attribution and license

Based on [KarmaDevz/GeForce-NOW-Rich-Presence v3.3.5](https://github.com/KarmaDevz/GeForce-NOW-Rich-Presence/tree/v3.3.5). Original copyright (c) 2026 KarmaDevz; the original [license and usage notice](UPSTREAM-LICENSE.txt) are preserved. The installers retrieve the pinned upstream release, remove promotional buttons, and package its engine using [PyInstaller](https://pyinstaller.org/en/stable/operating-mode.html).

Cloud Presence is an independent project, not affiliated with NVIDIA or Discord. The app must remain running in the tray to publish live activity. Local builds are not vendor-signed releases.

## Troubleshooting

- Make sure the Discord desktop app is open and activity sharing is enabled.
- Quit older Rich Presence clients so their activity does not compete.
- Open the Cloud Presence tray menu and choose **Open log** for diagnostics.
- On macOS, window-title permissions may be needed; the upstream detector also supports a local-log fallback.
- For further details, see the platform-specific readmes or the [Discord activity sharing guide](https://support.discord.com/hc/en-us/articles/7931156448919-Activity-Sharing-on-Discord-FAQ).
