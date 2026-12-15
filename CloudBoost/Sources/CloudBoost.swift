import AppKit
import CoreWLAN
import Darwin

struct CommandResult {
    let status: Int32
    let output: String
}
func run(_ path: String, _ args: [String]) -> CommandResult {
    let p = Process()
    let pipe = Pipe()
    p.executableURL = URL(fileURLWithPath: path)
    p.arguments = args
    p.standardOutput = pipe
    p.standardError = pipe
    var env = ProcessInfo.processInfo.environment
    env["LC_ALL"] = "C"
    p.environment = env
    do {
        try p.run()
        let data = pipe.fileHandleForReading.readDataToEndOfFile()
        p.waitUntilExit()
        return CommandResult(status: p.terminationStatus, output: String(decoding: data, as: UTF8.self))
    } catch {
        return CommandResult(status: -1, output: error.localizedDescription)
    }
}
func match(_ pattern: String, _ text: String) -> [String]? {
    guard let regex = try? NSRegularExpression(pattern: pattern),
          let item = regex.firstMatch(in: text, range: NSRange(text.startIndex..., in: text)) else { return nil }
    return (0..<item.numberOfRanges).map { i in
        if let r = Range(item.range(at: i), in: text) { return String(text[r]) }
        return ""
    }
}
struct Probe {
    let target: String
    let loss: Double?
    let avg: Double?
    let variation: Double?
    var display: String {
        guard let loss = loss else { return "unavailable (no valid ping summary)" }
        guard let avg = avg else { return String(format: "%.0f%% no replies", loss) }
        return String(format: "%.1f ms · %.0f%% loss · %.1f ms variation", avg, loss, variation ?? 0)
    }
}
func parsePing(_ target: String, _ result: String) -> Probe {
    let loss = match(#"([0-9.]+)% packet loss"#, result).flatMap { Double($0[1]) }
    let stats = match(#"= ([0-9.]+)/([0-9.]+)/([0-9.]+)/([0-9.]+) ms"#, result)
    return Probe(target: target, loss: loss, avg: stats.flatMap { Double($0[2]) }, variation: stats.flatMap { Double($0[4]) })
}
func validHost(_ host: String) -> Bool {
    guard !host.isEmpty, host.count <= 253, !host.hasPrefix("-") else { return false }
    return host.range(of: #"^[A-Za-z0-9][A-Za-z0-9.-]*$"#, options: .regularExpression) != nil
}
func probe(_ host: String) -> Probe {
    guard validHost(host) else { return Probe(target: host, loss: nil, avg: nil, variation: nil) }
    return parsePing(host, run("/sbin/ping", ["-n", "-c", "4", "-W", "1000", "-t", "6", host]).output)
}
func field(_ key: String, _ body: String) -> String? {
    for line in body.components(separatedBy: .newlines) {
        let s = line.trimmingCharacters(in: .whitespaces)
        if s.hasPrefix(key + ":") { return String(s.dropFirst(key.count + 1)).trimmingCharacters(in: .whitespaces) }
    }
    return nil
}
struct Sample {
    let time: Date
    let gateway: Probe?
    let internet: Probe
    let custom: Probe?
    let wifi: String
    let awdl: String
    let route: String
    let traffic: String
    var diagnosis: String {
        if let g = gateway, let l = g.loss, l > 0, let e = internet.loss, e > 0 {
            return "Loss on both probes: inspect Wi-Fi/router first; ICMP behavior may differ."
        }
        if let g = gateway, g.loss == 0, let e = internet.loss, e > 0 {
            return "Gateway OK, internet probe lost replies: investigate ISP/upstream route or ICMP filtering."
        }
        if let c = custom, let loss = c.loss, loss > 0, internet.loss == 0 {
            return "Custom destination lost replies; endpoint or route may be limiting ICMP."
        }
        if internet.loss == 0, gateway?.loss == 0 {
            return "No loss in this short sample. Use GeForce NOW's own network test for streaming-path results."
        }
        return "Inconclusive. ICMP might be blocked; verify using the in-game network overlay."
    }
}
func awdlState() -> String {
    let r = run("/sbin/ifconfig", ["awdl0"])
    guard r.status == 0, let flags = match(#"flags=\d+<([^>]+)>"#, r.output) else { return "Unavailable" }
    return flags[1].split(separator: ",").contains("UP") ? "Up" : "Down"
}
func wifiSnapshot() -> String {
    guard let w = CWWiFiClient.shared().interface(), w.powerOn() else { return "Wi-Fi off or unavailable" }
    let rssi = w.rssiValue(), noise = w.noiseMeasurement(), rate = w.transmitRate()
    let channel = w.wlanChannel()?.channelNumber
    let freq = channel.map { $0 <= 14 ? "2.4 GHz" : "5 GHz (or other band)" } ?? "Unknown band"
    guard rssi < 0, rate > 0 else { return "Wi-Fi metrics unavailable; may be disconnected" }
    return "\(freq) · ch \(channel.map(String.init) ?? "?") · RSSI \(rssi) dBm · SNR \(noise < 0 ? String(rssi-noise) + " dB" : "N/A") · link \(Int(rate)) Mbps"
}
func bytesForInterface(_ iface: String) -> (UInt64, UInt64)? {
    guard !iface.isEmpty else { return nil }
    let out = run("/usr/sbin/netstat", ["-ibn", "-I", iface]).output
    let lines = out.split(separator: "\n").map { $0.split(whereSeparator: { $0.isWhitespace }).map(String.init) }
    guard let head = lines.first, let i = head.firstIndex(of: "Ibytes"), let o = head.firstIndex(of: "Obytes") else { return nil }
    guard let row = lines.dropFirst().first(where: { $0.first == iface && $0.contains(where: { $0.hasPrefix("<Link#") }) }),
          row.count > max(i,o), let rx = UInt64(row[i]), let tx = UInt64(row[o]) else { return nil }
    return (rx, tx)
}
func quote(_ s: String) -> String { "'" + s.replacingOccurrences(of: "'", with: "'\\''") + "'" }

final class Controller: NSObject, NSApplicationDelegate {
    private let status = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
    private let menu = NSMenu()
    private let worker = DispatchQueue(label: "cloudboost.probe", qos: .utility)
    private let privilege = DispatchQueue(label: "cloudboost.awdl", qos: .utility)
    private var timer: Timer?
    private var samples: [Sample] = []
    private var lastProbe = Date.distantPast
    private var busy = false
    private var active = false
    private var autoSession = false
    private var gfnWasOpen = false
    private var awake: Process?
    private var awdlAnchor: Process?
    private var awdlPending = false
    private var awdlMessage = "Not managed"
    private var syncGuard: Process?
    private var syncMessage = "Not paused"
    private var lastBytes: (String, UInt64, UInt64, Date)?
    private let defaults = UserDefaults.standard
    private let syncIDs = ["com.getdropbox.dropbox", "com.microsoft.OneDrive", "com.google.drivefs"]
    private var auto: Bool { defaults.bool(forKey: "auto") }
    private var useAWDL: Bool { defaults.bool(forKey: "awdl") }
    private var pauseSync: Bool { defaults.bool(forKey: "sync") }
    private var keepAwake: Bool { defaults.object(forKey: "awake") as? Bool ?? true }
    private var host: String { defaults.string(forKey: "host") ?? "" }
    private var gfn: Bool {
        NSWorkspace.shared.runningApplications.contains { app in
            if app.isTerminated { return false }
            let name = app.localizedName?.lowercased() ?? ""
            let bundle = app.bundleIdentifier?.lowercased() ?? ""
            return name == "geforce now" || bundle == "com.nvidia.gfn" || bundle == "com.nvidia.geforcenow"
        }
    }
    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.accessory)
        if let b = status.button { b.title = "CB"; b.toolTip = "CloudBoost for GeForce NOW" }
        menu.autoenablesItems = false
        status.menu = menu
        rebuild()
        timer = Timer.scheduledTimer(withTimeInterval: 5, repeats: true) { [weak self] _ in self?.tick() }
        timer?.tolerance = 1
        tick()
    }
    func applicationWillTerminate(_ notification: Notification) {
        timer?.invalidate()
        end()
    }
    @objc private func tick() {
        let open = gfn
        if auto && open && !gfnWasOpen && !active { begin(automatic: true) }
        if !open && autoSession { end() }
        gfnWasOpen = open
        if active && Date().timeIntervalSince(lastProbe) >= 20 { collect() }
        rebuild()
    }
    private func add(_ title: String, _ action: Selector? = nil, checked: Bool = false, enabled: Bool = true) {
        let item = NSMenuItem(title: title, action: action, keyEquivalent: "")
        item.target = self
        item.isEnabled = enabled && action != nil
        if checked { item.state = .on }
        menu.addItem(item)
    }
    private func rebuild() {
        status.button?.title = active ? "CB ●" : "CB"
        menu.removeAllItems()
        add("CloudBoost  ·  " + (active ? "Gaming mode ON" : "Standby"))
        add("GeForce NOW: " + (gfn ? "Detected" : "Not detected"))
        menu.addItem(.separator())
        add(active ? "Stop gaming mode & restore" : "Start gaming mode", #selector(toggle))
        add("Auto gaming mode when GFN opens", #selector(toggleAuto), checked: auto)
        add("Disable AWDL during gaming (admin)", #selector(toggleAWDL), checked: useAWDL, enabled: !active)
        add("Pause supported sync apps during gaming", #selector(toggleSync), checked: pauseSync, enabled: !active)
        add("Prevent idle sleep during gaming", #selector(toggleAwake), checked: keepAwake, enabled: !active)
        add("AWDL management: " + awdlMessage)
        add("Sync apps: " + syncMessage)
        menu.addItem(.separator())
        if let s = samples.last {
            add("Gateway: " + (s.gateway?.display ?? "Not found"))
            add("Internet (1.1.1.1): " + s.internet.display)
            if let c = s.custom { add("\(c.target): " + c.display) }
            add("Wi-Fi: " + s.wifi)
            add("AWDL: " + s.awdl + "  ·  Route: " + s.route)
            add("Interface traffic: " + s.traffic)
        } else { add("No measurements yet") }
        add(busy ? "Measuring…" : "Run network check", #selector(checkNow), enabled: !busy)
        add("Set optional destination to compare…", #selector(setHost))
        add("View diagnostics & recommendations…", #selector(details))
        add("Export session history (CSV)…", #selector(export), enabled: !samples.isEmpty)
        menu.addItem(.separator())
        add("GeForce NOW service status", #selector(serviceStatus))
        add("Launch at login…", #selector(login))
        add("About / Safety notes", #selector(about))
        add("Quit CloudBoost", #selector(quit))
    }
    private func confirm(_ title: String, _ message: String) -> Bool {
        NSApp.activate(ignoringOtherApps: true)
        let a = NSAlert()
        a.messageText = title; a.informativeText = message
        a.addButton(withTitle: "Continue"); a.addButton(withTitle: "Cancel")
        return a.runModal() == .alertFirstButtonReturn
    }
    private func info(_ title: String, _ message: String) {
        NSApp.activate(ignoringOtherApps: true)
        let a = NSAlert()
        a.messageText = title; a.informativeText = message
        a.runModal()
    }
    @objc private func toggle() { active ? end() : begin(automatic: false); rebuild() }
    @objc private func toggleAuto() {
        defaults.set(!auto, forKey: "auto")
        if auto { gfnWasOpen = false; tick() } else if autoSession { end() }
        rebuild()
    }
    @objc private func toggleAWDL() {
        if useAWDL { defaults.set(false, forKey: "awdl") }
        else if confirm("Temporarily disable AWDL?", "AirDrop, Handoff, Universal Clipboard and related features may stop working during gaming. CloudBoost will ask for an administrator password to make the change and restore the original UP state when gaming mode ends. Quit AWDLControl first to avoid conflicts.") { defaults.set(true, forKey: "awdl") }
        rebuild()
    }
    @objc private func toggleSync() {
        if pauseSync { defaults.set(false, forKey: "sync") }
        else if confirm("Pause sync apps?", "Only running Dropbox, OneDrive and Google Drive desktop app processes are candidates. Save your work and finish important syncing first. Apps may temporarily freeze, and independent helper processes may continue. They are resumed automatically, not deleted or permanently disabled.") { defaults.set(true, forKey: "sync") }
        rebuild()
    }
    @objc private func toggleAwake() { defaults.set(!keepAwake, forKey: "awake"); rebuild() }
    private func begin(automatic: Bool) {
        guard !active else { return }
        active = true; autoSession = automatic; lastProbe = .distantPast
        if keepAwake {
            let p = Process(); p.executableURL = URL(fileURLWithPath: "/usr/bin/caffeinate")
            p.arguments = ["-i", "-w", String(ProcessInfo.processInfo.processIdentifier)]
            do { try p.run(); awake = p } catch { awake = nil }
        }
        if pauseSync { startSync() }
        if useAWDL { startAWDL() }
        collect()
    }
    private func end() {
        active = false; autoSession = false
        if let p = awake, p.isRunning { p.terminate() }; awake = nil
        if let p = syncGuard, p.isRunning { p.terminate() }; syncGuard = nil
        if let p = awdlAnchor, p.isRunning { p.terminate() }; awdlAnchor = nil
        if !awdlPending { awdlMessage = "Released; watchdog requested to restore original state" }
        syncMessage = "Released; watchdog requested to resume apps"
    }
    private func startSync() {
        let apps = NSWorkspace.shared.runningApplications.filter { app in
            guard let id = app.bundleIdentifier else { return false }
            return syncIDs.contains(id) && !app.isTerminated
        }
        guard !apps.isEmpty else { syncMessage = "No supported sync apps open"; return }
        let script = Bundle.main.url(forResource: "sync-guard", withExtension: "sh")
        guard let url = script else { syncMessage = "Missing watchdog"; return }
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/bash")
        p.arguments = [url.path, String(ProcessInfo.processInfo.processIdentifier)] + apps.map { String($0.processIdentifier) }
        do { try p.run(); syncGuard = p; syncMessage = "Pause requested: " + apps.compactMap { $0.localizedName }.joined(separator: ", ") }
        catch { syncMessage = "Could not start watchdog" }
    }
    private func startAWDL() {
        guard !awdlPending else { awdlMessage = "Previous authorization still pending"; return }
        let anchor = Process()
        anchor.executableURL = URL(fileURLWithPath: "/bin/sleep"); anchor.arguments = ["43200"]
        do { try anchor.run() } catch { awdlMessage = "Could not start session guard"; return }
        awdlAnchor = anchor; awdlPending = true; awdlMessage = "Waiting for authorization"
        let owner = ProcessInfo.processInfo.processIdentifier
        let child = anchor.processIdentifier
        // The privileged program is fixed, with only numeric PIDs inserted. No writable script is executed as root.
        let guardScript = """
        owner=\(owner); anchor=\(child)
        alive() { /bin/kill -0 "$owner" 2>/dev/null && /bin/kill -0 "$anchor" 2>/dev/null && [ "$(/bin/ps -p "$anchor" -o ppid= | /usr/bin/tr -d ' ')" = "$owner" ]; }
        alive || exit 5
        flags=$(/sbin/ifconfig awdl0 2>/dev/null | /usr/bin/head -n 1) || exit 6
        case "$flags" in *'<UP,'*|*',UP,'*|*',UP>'*) ;; *) exit 7;; esac
        changed=0
        restore() { if [ "$changed" = 1 ]; then /sbin/ifconfig awdl0 up >/dev/null 2>&1; fi; }
        trap 'restore; exit' HUP INT TERM
        trap restore EXIT
        alive || exit 5
        changed=1
        /sbin/ifconfig awdl0 down || exit 8
        count=0
        while alive && [ "$count" -lt 21600 ]; do /bin/sleep 2; count=$((count+1)); done
        """
        // Return from authorization promptly while a bounded watchdog owns restoration.
        // If authorization is cancelled or the session ended, the watchdog never changes AWDL.
        let launch = "/bin/sh -c " + quote(guardScript) + " </dev/null >/dev/null 2>&1 &"
        privilege.async { [weak self] in
            let result = run("/usr/bin/osascript", ["-e", "on run argv", "-e", "do shell script (item 1 of argv) with administrator privileges", "-e", "end run", launch])
            // Check actual state after a short settling time. No repeated down commands.
            Thread.sleep(forTimeInterval: 1)
            let observed = awdlState()
            DispatchQueue.main.async {
                guard let self = self else { return }
                self.awdlPending = false
                if self.active && self.awdlAnchor === anchor {
                    self.awdlMessage = result.status == 0 ? "Observed: \(observed); watchdog bounded to session" : "Authorization cancelled or failed"
                } else { self.awdlMessage = "Session ended; watchdog released" }
                self.rebuild()
            }
        }
    }
    @objc private func checkNow() { collect() }
    private func collect() {
        guard !busy else { return }
        busy = true; lastProbe = Date(); let target = host; let previous = lastBytes
        rebuild()
        worker.async { [weak self] in
            let routing = run("/sbin/route", ["-n", "get", "default"]).output
            let gateway = field("gateway", routing)
            let iface = field("interface", routing) ?? ""
            let now = Date()
            let counters = bytesForInterface(iface)
            var traffic = "Next sample establishes rate"
            if let p = previous, let c = counters, p.0 == iface, c.0 >= p.1, c.1 >= p.2 {
                let t = now.timeIntervalSince(p.3)
                if t > 0 { traffic = String(format: "↓ %.2f ↑ %.2f Mbps (all apps)", Double(c.0-p.1)*8/t/1e6, Double(c.1-p.2)*8/t/1e6) }
            }
            let gw = gateway.flatMap { validHost($0) ? probe($0) : nil }
            let internet = probe("1.1.1.1")
            let extra = target.isEmpty ? nil : probe(target)
            let sample = Sample(time: now, gateway: gw, internet: internet, custom: extra,
                                wifi: wifiSnapshot(), awdl: awdlState(), route: iface.isEmpty ? "unknown" : iface, traffic: traffic)
            DispatchQueue.main.async {
                guard let self = self else { return }
                self.busy = false
                if let c = counters { self.lastBytes = (iface, c.0, c.1, now) }
                else { self.lastBytes = nil }
                self.samples.append(sample)
                if self.samples.count > 720 { self.samples.removeFirst(self.samples.count-720) }
                self.rebuild()
            }
        }
    }
    @objc private func setHost() {
        NSApp.activate(ignoringOtherApps: true)
        let a = NSAlert(); a.messageText = "Optional comparison destination"
        a.informativeText = "Enter an IPv4 address or hostname you trust. Leave blank to disable. ICMP probes do not measure GeForce NOW's actual UDP stream; use NVIDIA's network test for that."
        let f = NSTextField(frame: NSRect(x: 0, y: 0, width: 310, height: 24)); f.stringValue = host; a.accessoryView = f
        a.addButton(withTitle: "Save"); a.addButton(withTitle: "Cancel")
        guard a.runModal() == .alertFirstButtonReturn else { return }
        let value = f.stringValue.trimmingCharacters(in: .whitespacesAndNewlines)
        guard value.isEmpty || validHost(value) else { info("Invalid destination", "Enter a hostname or IPv4 address without a URL, port or spaces."); return }
        defaults.set(value, forKey: "host"); rebuild()
    }
    @objc private func details() {
        let s = samples.last
        info("Connection diagnostics", (s?.diagnosis ?? "Run a network check first.") + "\n\nEach target uses four tiny ICMP probes. Variation is ping RTT standard deviation, not streaming jitter. Interface traffic is total traffic, not background-only.\n\nFor a stable 100 Mbps link, start with 1080p/60 FPS and 25–35 Mbps max bitrate. An Ethernet adapter or 5 GHz near the router can help. In GeForce NOW, use Settings → Test Network and the in-game statistics overlay (Cmd+N if supported). If only the game shows loss, check the service status and report the route to NVIDIA/ISP.\n\nCloudBoost will not force DNS, MTU, TCP buffers, firewall or L4S changes.")
    }
    @objc private func export() {
        NSApp.activate(ignoringOtherApps: true)
        let panel = NSSavePanel(); panel.nameFieldStringValue = "CloudBoost-session.csv"; panel.allowedFileTypes = ["csv"]
        guard panel.runModal() == .OK, let url = panel.url else { return }
        func cell(_ value: String) -> String { "\"" + value.replacingOccurrences(of: "\"", with: "\"\"") + "\"" }
        func num(_ x: Double?) -> String { x.map { String($0) } ?? "" }
        let fmt = ISO8601DateFormatter()
        var rows = ["time,gateway,gateway_avg_ms,gateway_loss_pct,gateway_rtt_stddev_ms,internet_avg_ms,internet_loss_pct,internet_rtt_stddev_ms,custom_target,custom_avg_ms,custom_loss_pct,custom_rtt_stddev_ms,wifi,awdl,interface,traffic,diagnosis"]
        for s in samples {
            rows.append([fmt.string(from:s.time),s.gateway?.target ?? "",num(s.gateway?.avg),num(s.gateway?.loss),num(s.gateway?.variation),num(s.internet.avg),num(s.internet.loss),num(s.internet.variation),s.custom?.target ?? "",num(s.custom?.avg),num(s.custom?.loss),num(s.custom?.variation),s.wifi,s.awdl,s.route,s.traffic,s.diagnosis].map(cell).joined(separator:","))
        }
        do { try (rows.joined(separator:"\n") + "\n").write(to:url, atomically:true, encoding:.utf8) }
        catch { info("Export failed", error.localizedDescription) }
    }
    @objc private func login() { info("Launch at login (optional)", "On Monterey: System Preferences → Users & Groups → Login Items → + → select CloudBoost.app. To remove it, select it and click −. Gaming mode remains opt-in.") }
    @objc private func serviceStatus() { if let u = URL(string: "https://status.geforcenow.com/") { NSWorkspace.shared.open(u) } }
    @objc private func about() { info("CloudBoost 1.0", "Native Intel macOS menu-bar utility. No telemetry, no bundled runtime, no permanent system daemon. Standby checks application state only. Gaming mode runs a small periodic network sample. Samples are kept in memory (up to 720) until quit; export them if needed.\n\nAWDL is an optional experimental change, not a guarantee. Do not run another AWDL utility at the same time. If another process changes AWDL, CloudBoost does not fight it. If recovery is needed, restart your Mac or run sudo ifconfig awdl0 up.\n\nNever disables security, software updates, iCloud daemons, Wi-Fi or Bluetooth.") }
    @objc private func quit() { NSApp.terminate(nil) }
}

if CommandLine.arguments.contains("--self-test") {
    let good = parsePing("example", "4 packets transmitted, 4 packets received, 0.0% packet loss\nround-trip min/avg/max/stddev = 10.000/12.500/15.000/2.000 ms")
    precondition(good.loss == 0 && good.avg == 12.5 && good.variation == 2)
    let lost = parsePing("example", "4 packets transmitted, 0 packets received, 100.0% packet loss")
    precondition(lost.loss == 100 && lost.avg == nil)
    precondition(parsePing("example", "ping: unknown host").loss == nil)
    precondition(validHost("1.1.1.1") && validHost("test.example.com") && !validHost("-c") && !validHost("x;id"))
    precondition(field("gateway", "    gateway: 192.168.1.1") == "192.168.1.1")
    precondition(quote("a'b") == "'a'\\''b'")
    print("CloudBoost parser tests passed")
    exit(0)
}
let app = NSApplication.shared
let controller = Controller()
app.delegate = controller
app.run()
