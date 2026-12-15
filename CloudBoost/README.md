# CloudBoost 1.0 — GeForce NOW network companion for Intel Macs

Designed for Intel Macs, including the mid-2015 MacBook Pro, and cloud gaming over Ethernet or 5 GHz Wi-Fi. Native Swift/AppKit menu-bar app; no Electron, Python, browser engine, third-party dependency or permanent root daemon.

## Install on your Mac

1. Unzip the package on the Mac. Quit AWDLControl and turn off its login item if previously enabled. Restore AWDL in that tool before quitting.
2. Open **Install CloudBoost.app**. If macOS blocks an unsigned installer, review its source and use Finder's Control-click → Open (if permitted). Do not disable Gatekeeper. The fallback is **Install.command**.
3. If prompted, install Apple's free Command Line Tools and reopen the installer. The app is compiled locally, parser self-tests run, and the binary is ad-hoc signed. Installation requires a compatible Swift 5 compiler/SDK and macOS Big Sur 11 or later (Monterey is the intended target). No Terminal commands are needed with the installer app.
4. Find **CB** in your menu bar. Click Run network check. Enable AWDL and/or sync pause only if desired, then Start gaming mode. Choose Stop gaming mode & restore when finished.
5. Enable automatic mode if you want gaming mode when the GeForce NOW desktop application opens and restoration when it exits. This is app-level detection, not individual game detection.
6. Optional: add CloudBoost to Monterey's Login Items using System Preferences → Users & Groups. The app is in ~/Applications.

The package contains source and a one-time local build installer — **not a precompiled/notarized macOS binary**. It was authored and inspected on Linux; no Mac SDK or physical Mac was available for compilation/runtime validation. A standalone GitHub Actions workflow is included for optional Intel CI builds; when browsing this repository's subdirectory, it is a reference workflow, not a root-level active workflow. If compilation fails, send the build log from ~/Library/Logs/CloudBoost-build.log.

## What the menu does

- Standby: polls the running application list every 5 seconds; no recurring network pings or privileged service.
- Gaming mode: checks default gateway, internet ICMP target (1.1.1.1) and an optional trusted IPv4/hostname approximately every 20 seconds, using four ping packets per destination. Checks route/interface, Wi-Fi channel, RSSI, SNR, link rate and total interface throughput (not an internet speed test).
- Diagnostic hints: distinguish simultaneous gateway/internet reply loss from internet-only reply loss; these are clues rather than conclusive cause attribution. Hosts/router can filter ICMP.
- Optional AWDL: requests macOS administrator authorization; fixed-command bounded watchdog manages awdl0, attempts to restore only if originally UP, and exits when the session anchor or app dies. Does not continuously force AWDL down. If another app changes the state, it will not fight it. AWDL changes can affect AirDrop, Handoff and related features. Quit other AWDL utilities first. Recovery: restart the Mac or use `sudo /sbin/ifconfig awdl0 up` when you want AWDL restored. The helper is not installed persistently and is limited to 12 hours.
- Optional sync pause: SIGSTOP only the running main processes of Dropbox, OneDrive and Google Drive, after an explicit opt-in. A user-level watchdog resumes the same process identities on exit/parent death. It does not close documents, disable login items, or promise to stop independent helpers. It may temporarily freeze those apps. Finish critical transfers first. Avoid overlapping pause tools.
- Optional idle-sleep prevention: caffeinate, scoped to app/session; does not force CPU speed or prevent manual sleep.
- Up to 720 recent measurements in memory; export CSV before quitting if you want a persistent record.
- NVIDIA service-status shortcut, custom comparison host, and manual login-item instructions.

## What it intentionally does not do

No forced DNS changes, no firewall or SIP changes, no unloading Apple system daemons (including updates, security, iCloud and Bluetooth), no packet spoofing, no automatic changes to MTU, TCP settings, bandwidth limits, QoS or L4S. Those could cause side effects, may not help UDP streaming, and need network-specific evidence. It does not inspect GeForce NOW traffic, claim to measure streaming packet loss or automatically fix NVIDIA's server or ISP routing. It does not use private game APIs or inject into the client. There is no telemetry or account requirement.

## Suggested connection test

Start with GeForce NOW 1080p/60 FPS, a custom max bitrate around 25–35 Mbps for a stable 100 Mbps connection (trial setting), and Ethernet or 5 GHz Wi-Fi. Run NVIDIA's built-in network test. Compare a session with AWDL off versus on, keep bitrate/server constant, and inspect the in-game statistics overlay. Compare gateway and internet results in the CSV; if the gateway is clean but GeForce NOW exhibits loss, check NVIDIA's status page and contact your ISP or NVIDIA with timestamps. A 100 Mbps plan alone cannot guarantee stable latency.

## Build/test

```sh
bash build.sh
```

This compiles Intel x86_64 with deployment target macOS 11, runs the built-in parser tests, and signs/verifies the local app. The CI workflow packages a ZIP on a macOS Intel runner; the local Linux environment cannot execute the app.

## Sources

- Apple supported Mac models: https://support.apple.com/en-euro/108052
- Apple CoreWLAN interface metrics: https://developer.apple.com/documentation/corewlan/cwinterface
- Apple Wireless Diagnostics: https://support.apple.com/guide/mac-help/use-wireless-diagnostics-mchlf4de377f/mac
- NVIDIA system requirements: https://www.nvidia.com/en-us/geforce-now/system-reqs/
- NVIDIA service status: https://status.geforcenow.com/
- NVIDIA network test: https://support-shield.nvidia.com/geforce-now-user-guide/A_Closer_Look_at_Settings.htm

Unofficial independent utility; not affiliated with NVIDIA or Apple.

## License

CloudBoost's original source is available under the [MIT License](LICENSE). Third-party names and trademarks belong to their respective owners.
