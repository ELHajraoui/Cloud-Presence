# Cloud Presence

Game-only Discord Rich Presence for GeForce NOW on macOS and Windows, with one-time installers and no promotional buttons.

Cloud Presence packages the original GeForce NOW Rich Presence v3.3.5 engine into a normal desktop tray application. It tracks the game you actually stream and publishes its name, artwork and elapsed time through Discord RPC, without the two promotional links.

## Companion utility: CloudBoost

[CloudBoost 1.0](CloudBoost/README.md) is a native Intel macOS network diagnostic and gaming-mode companion for GeForce NOW. It monitors gateway and internet responsiveness, Wi-Fi link metrics and interface throughput; optional, reversible AWDL and sync-app controls require user opt-in. It is a source-build project, not a notarized macOS binary; macOS compilation and live performance validation are still pending.

- [Source and installation guide](CloudBoost/README.md)
- [CloudBoost-1.0-Intel-Mac.zip](downloads/CloudBoost-1.0-Intel-Mac.zip)
- [Validation notes](CloudBoost/VALIDATION.md)

## Downloads

| Edition | Installer archive | Build requirements | Status |
| --- | --- | --- | --- |
| macOS | [CloudPresenceMac-Original.zip](downloads/CloudPresenceMac-Original.zip) | Intel or Apple Silicon Mac, Python 3.12, Apple Command Line Tools | IPC worker v2 + environment-based launch v3; manual method confirmed by user |
| Windows | [CloudPresenceWindows.zip](downloads/CloudPresenceWindows.zip) | Windows 10/11 x64, Python 3.12 | Game resolver v2 tested; live Windows testing pending |

These are **source-build installers**, not already compiled binaries. Internet access is required for the one-time build. After installation, the packaged application includes its Python runtime; no separate Python process or command-line window is needed during normal use.

## December 14, 2026 — Mac session detector v3.1 hotfix

Restores the upstream-compatible NVIDIA console.log title fallback after the
user's Mac could not read GFN window titles. Broad AppleScript window matching,
bounded log reads, process/streamer checks and rotation handling are included.
24 simulated regression tests passed; native Mac validation is pending. Log
fallback estimates the current title and may retain it if no session-end
indicator is available. Windows is unchanged.

## December 14, 2026 — session detector v3 (both platforms)

- Enumerates GeForce NOW-owned windows rather than stopping at the first lobby window.
- Shares the local-first game resolver on Windows and macOS, including offline NieR matching; no blocking Steam lookup.
- Retains the observed game start when Discord matching is delayed, and tolerates short window-access interruptions without relying on old launch logs.
- Adds a local session journal (tray menu: **Open local session history**). It measures observed GeForce NOW window time, not Discord-verified playtime. No data is sent to a new server.
- Preserves the existing macOS RPC worker and microphone usage declaration.

This update does **not** register remote game executables with Discord, write Discord Recent Activity, or complete Orb Quests. Discord controls those features. Native desktop testing is pending; 13 platform-independent regression tests and both upstream patches passed.

## macOS reconnect update

The macOS IPC worker v2 addresses the reported connection-refused and closed-pipe errors. It tries available local Discord sockets, validates the handshake and activity acknowledgement, and creates a fresh real helper PID for each game session. It automatically replaces the helper after disconnection without restarting Discord. That earlier update preserved the artwork and menu-bar interface. Seven tests passed (including real subprocess lifecycle and simulated socket fallback, fragmented frames and acknowledgements); two real Unix-socket tests were skipped because the test environment blocks sockets. Live macOS/Discord testing remains necessary. Quit only Cloud Presence before reinstalling; Discord may stay open. That macOS-specific change did not affect Windows.

## macOS 15 microphone privacy repair

Two user-provided crash reports show TCC terminating GeForce NOW because the
responsible app Cloud Presence lacks NSMicrophoneUsageDescription. The installer
now adds this usage declaration before signing. Existing installations can run
`RepairMicrophone.command` in the ZIP after quitting Cloud Presence. This backs
up and re-signs Cloud Presence, without granting microphone access or changing
Discord or NVIDIA. Actual isolated streaming still requires live validation.

## GeForce NOW launch v3 (no sandbox)

The previous sandbox launcher caused NVIDIA startup errors on macOS 15.
It has been replaced with the standard macOS LaunchServices command using
a fresh private runtime directory for Discord IPC discovery:

```sh
rpcdir=$(mktemp -d /tmp/cloudpresence-rpc.XXXXXX) && /usr/bin/open --env "XDG_RUNTIME_DIR=$rpcdir" "/Applications/GeForceNOW.app"
```

The user confirmed that this manual command worked on their Mac. The menu
now uses the same method, with **Launch GeForce NOW normally** as a fallback.
Only the launched GeForce NOW receives the override; Cloud Presence and
Discord keep their original environment. No sandbox, system settings,
app modifications, or administrator rights are required. Quit GeForce NOW
once before using the redirected launch; Discord stays open. Switch games
normally within GeForce NOW. The launcher ignores zombie processes and
does not mistake persistent background helpers for an active game session.
This method relies on the client's IPC discovery implementation; it is
not an enforced security boundary. Integrated app launch still needs live
validation after installing the update.

[Discord RPC documentation](https://discord.com/developers/docs/topics/rpc)

Thirteen tests pass; two real Unix socket tests are skipped in the test environment.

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

**December 2026 game resolver update:** local-first title normalization fixes the reported NieR: Automata Game of the YoRHa Edition detection failure. Missing Steam IDs no longer block detection; unknown Discord titles use a single background lookup with backoff instead of permanently stopping after two attempts. Ambiguous matches remain unpublished. Existing user data is retained on reinstall. Eight resolver tests passed against the pinned upstream engine; Windows/Discord live validation is pending.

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

The original Cloud Presence launchers, integration code, tests and documentation are available under the [MIT License](LICENSE). Third-party material is not relicensed: the original upstream copyright, license and additional usage notice remain applicable to upstream material. The project is independently maintained and is at an early stage; public adoption is not yet established. See [CONTRIBUTING.md](CONTRIBUTING.md) for bug reports and patches.

Based on [KarmaDevz/GeForce-NOW-Rich-Presence v3.3.5](https://github.com/KarmaDevz/GeForce-NOW-Rich-Presence/tree/v3.3.5). Original copyright (c) 2026 KarmaDevz; the original [license and usage notice](UPSTREAM-LICENSE.txt) are preserved. The installers retrieve the pinned upstream release, remove promotional buttons, and package its engine using [PyInstaller](https://pyinstaller.org/en/stable/operating-mode.html).

Cloud Presence is an independent project, not affiliated with NVIDIA or Discord. The app must remain running in the tray to publish live activity. Local builds are not vendor-signed releases.

## Troubleshooting

- Make sure the Discord desktop app is open and activity sharing is enabled.
- Quit older Rich Presence clients so their activity does not compete.
- Open the Cloud Presence tray menu and choose **Open log** for diagnostics.
- On macOS, window-title permissions may be needed; the v3.1 Mac detector also supports the bounded local-log compatibility fallback.
- For further details, see the platform-specific readmes or the [Discord activity sharing guide](https://support.discord.com/hc/en-us/articles/7931156448919-Activity-Sharing-on-Discord-FAQ).

