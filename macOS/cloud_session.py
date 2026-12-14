"""Observe GFN-owned windows and local NVIDIA game logs, not synthetic processes.

The local journal estimates observed sessions, not Discord-verified playtime.
No Discord credentials or quest endpoints are used.
"""
import json
import logging
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from game_resolver import title_key

log = logging.getLogger("geforce_presence")
GFN_NAMES = {"geforcenow", "nvidiageforcenow", "geforcenowstreamer",
             "geforcenow.exe", "nvidiageforcenow.exe", "geforcenowstreamer.exe"}
LOBBY = {title_key(x) for x in (
    "GeForce NOW", "NVIDIA GeForce NOW", "Games", "My Library", "Library",
    "Settings", "Home", "Browse", "Search", "Login", "Sign In", "Log In",
    "Membership", "Profile", "Account", "Redeem", "Downloads",
    "Loading", "Connecting", "Waiting in queue", "Quit", "Error",
    "Problem Detected", "Application Launch failed", "Application resource corrupted",
)}
SUFFIX = re.compile(r"\s*(?:[-–—|:]\s*|\b(?:on|in|via|en)\s+)?(?:NVIDIA\s+)?GeForce\s*NOW\s*$", re.I)
PREFIX = re.compile(r"^(?:NVIDIA\s+)?GeForce\s*NOW\s*[-–—|:]\s*", re.I)


@dataclass(frozen=True)
class Window:
    title: str
    foreground: bool = False


@dataclass(frozen=True)
class Snapshot:
    running: bool
    windows: tuple = ()
    # A successful poll with zero windows is different from a failed query.
    readable: bool = True
    log_title: str = ""


def parse_title(raw):
    """Return candidate name and whether the title explicitly identifies GFN."""
    title = str(raw or "").strip()
    if not title or title_key(title) in LOBBY:
        return None
    if any(s in title.casefold() for s in (
        "application launch failed", "application resource corrupted", "problem detected"
    )):
        return None
    cleaned = PREFIX.sub("", title)
    cleaned = SUFFIX.sub("", cleaned).strip(" -–—|:")
    cleaned = cleaned.translate(str.maketrans("", "", "®™©")).strip()
    key = title_key(cleaned)
    if not key or key in LOBBY:
        return None
    return cleaned, title != cleaned and bool(PREFIX.search(title) or SUFFIX.search(title))


def select_title(windows, previous=None, known=lambda title: False):
    """Prefer a game window over lobby windows. Don't guess between equal candidates."""
    candidates = {}
    for win in windows:
        parsed = parse_title(win.title)
        if not parsed:
            continue
        title, marked = parsed
        key = title_key(title)
        # An explicit GFN title or known game's title is stronger evidence than
        # an arbitrary dialog caption. The foreground breaks ties.
        score = (int(marked or known(title)), int(win.foreground))
        if key not in candidates or score > candidates[key][1]:
            candidates[key] = (title, score)
    if not candidates:
        return None
    score = max(x[1] for x in candidates.values())
    best = [x[0] for x in candidates.values() if x[1] == score]
    if len(best) == 1:
        return best[0]
    return next((name for name in best if title_key(name) == title_key(previous)), None)


def _gfn_pids():
    import psutil
    found = set()
    for proc in psutil.process_iter(["name", "status"]):
        try:
            name = (proc.info.get("name") or "").casefold().replace(" ", "")
            if name in GFN_NAMES and proc.info.get("status") not in (
                    psutil.STATUS_ZOMBIE, psutil.STATUS_DEAD):
                found.add(proc.pid)
        except (psutil.NoSuchProcess, psutil.AccessDenied, OSError):
            continue
    return found


def windows_snapshot():
    import win32gui
    import win32process
    pids = _gfn_pids()
    if not pids:
        return Snapshot(False)
    found = []
    fg = win32gui.GetForegroundWindow()

    def inspect(hwnd, _):
        try:
            if not win32gui.IsWindowVisible(hwnd):
                return True
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            if pid in pids:
                title = win32gui.GetWindowText(hwnd)
                if title:
                    found.append(Window(title, hwnd == fg))
        except Exception:
            pass  # Window can disappear during enumeration.
        return True

    win32gui.EnumWindows(inspect, None)
    return Snapshot(True, tuple(found))


# Preserve upstream v3.3.5's broad AppleScript process matching. The exact-name
# filter in detector v3 excluded some legitimate GFN window-owning helpers.
MAC_SCRIPT = '''
tell application "System Events"
    set titles to {}
    set gfnProcesses to every process whose name contains "GeForce"
    repeat with p in gfnProcesses
        try
            set windowNames to name of every window of p
            repeat with t in windowNames
                if t is not missing value and t is not "" then set end of titles to t as text
            end repeat
        end try
    end repeat
    set AppleScript's text item delimiters to linefeed
    return titles as text
end tell
'''

# The two game launch markers are the same ones used by upstream v3.3.5.
# Read a bounded tail, not the entire NVIDIA log every 10 seconds.
GAME_MARKER = re.compile(r'"DRSAppName"\s*:\s*("(?:\\.|[^"\\])*")|Launch game\s+([^\r\n\[]+)', re.I)
END_MARKER = re.compile(
    r"\b(?:stream(?:ing)?|game) session (?:ended|closed|terminated|disconnected)\b",
    re.I,
)


def _mac_processes():
    import psutil
    found = []
    for proc in psutil.process_iter(["name", "status", "create_time"]):
        try:
            name = (proc.info.get("name") or "").casefold().replace(" ", "")
            if name.startswith(("geforcenow", "nvidiageforcenow")) and proc.info.get("status") not in (
                    psutil.STATUS_ZOMBIE, psutil.STATUS_DEAD):
                found.append((proc.pid, name, proc.info.get("create_time") or 0))
        except (psutil.NoSuchProcess, psutil.AccessDenied, OSError):
            continue
    return found


class MacLogFallback:
    """Best-effort local log detection, scoped to a running GFN client.

    A title remains a hint, not proof of the current game or verified playtime.
    When a dedicated streamer is observed, its exit clears old log presence.
    """
    def __init__(self, path, tail_bytes=1024*1024):
        self.path = Path(path)
        self.tail_bytes = tail_bytes
        self.signature = None
        self.event = None
        self.event_id = None
        self.blocked_id = None
        self.saw_streamer = False
        self.client_identity = None

    def closed(self):
        # Do not replay the same historical launch after the client exits.
        if self.event_id is not None:
            self.blocked_id = self.event_id
        self.event = None
        self.signature = None
        self.saw_streamer = False
        self.client_identity = None

    def read(self, processes):
        if not processes:
            self.closed()
            return ""
        main = [(pid, start) for pid, name, start in processes
                if name in ("geforcenow", "nvidiageforcenow")]
        identity = tuple(sorted(main or [min(((pid, start) for pid, _, start in processes), key=lambda pair: pair[1])]))
        started = min(start for _, start in identity)
        if self.client_identity is not None and self.client_identity != identity:
            self.closed()
        self.client_identity = identity
        streamer = any("streamer" in name for _, name, _ in processes)
        streamer_ended = self.saw_streamer and not streamer
        if streamer:
            self.saw_streamer = True
        try:
            stat = self.path.stat()
            if started and stat.st_mtime < started - 2:
                return ""
            sig = (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns)
            if sig != self.signature:
                with self.path.open("rb") as f:
                    f.seek(max(0, stat.st_size - self.tail_bytes))
                    offset = f.tell()
                    tail = f.read(self.tail_bytes)
                # Decode using replacement for truncated/non-UTF8 records.
                # Match on bytes to retain absolute byte positions across polls.
                matches = []
                decoded = tail.decode("latin-1")
                for m in GAME_MARKER.finditer(decoded):
                    try:
                        raw = (m.group(1) or m.group(2)).encode("latin-1").decode("utf-8", errors="replace")
                        name = json.loads(raw) if m.group(1) else raw.strip()
                    except (ValueError, UnicodeError):
                        continue
                    parsed = parse_title(name)
                    if parsed:
                        matches.append((m.start(), parsed[0]))
                matches += [(m.start(), "") for m in END_MARKER.finditer(decoded)]
                if matches:
                    pos, title = max(matches, key=lambda pair: pair[0])
                    event_id = (stat.st_dev, stat.st_ino, offset + pos, title)
                    self.event_id = event_id
                    self.event = title if event_id != self.blocked_id else None
                elif self.signature and (self.signature[:2] != sig[:2] or sig[2] < self.signature[2]):
                    # Rotated/truncated log without a new launch: clear.
                    self.event = None
                    self.event_id = None
                self.signature = sig
        except OSError as exc:
            log.debug("GFN log fallback unavailable: %s", exc)
            return ""
        if streamer_ended:
            self.blocked_id = self.event_id
            self.event = None
            self.saw_streamer = False
        return self.event or ""


_MAC_LOG = MacLogFallback(Path.home() / "Library/Application Support/NVIDIA/GeForceNOW/console.log")


def mac_snapshot():
    processes = _mac_processes()
    if not processes:
        _MAC_LOG.closed()
        return Snapshot(False)
    windows = ()
    readable = False
    try:
        result = subprocess.run(["/usr/bin/osascript", "-e", MAC_SCRIPT],
                                capture_output=True, text=True, timeout=7)
        if result.returncode == 0:
            windows = tuple(Window(t) for t in result.stdout.splitlines() if t.strip())
            readable = True
        else:
            log.debug("GFN AppleScript exit %s: %s", result.returncode, result.stderr.strip()[:200])
    except (OSError, subprocess.TimeoutExpired) as exc:
        log.debug("GFN AppleScript unavailable: %s", exc)
    # Consult the compatibility source whenever no game title is available.
    # Also keep its baseline current while windows are readable.
    fallback = _MAC_LOG.read(processes)
    return Snapshot(True, windows, readable, fallback)


def platform_snapshot():
    try:
        return windows_snapshot() if sys.platform == "win32" else mac_snapshot()
    except Exception as exc:
        log.debug("GFN window query failed: %s", exc)
        return Snapshot(True, readable=False)


class CloudSession:
    def __init__(self, journal, known=lambda title: False, snapshot=platform_snapshot,
                 clock=time.monotonic, wall=time.time, grace=15):
        self.journal = Path(journal)
        self.known = known
        self.snapshot = snapshot
        self.clock = clock
        self.wall = wall
        self.grace = grace
        self.title = None
        self.started_at = None
        self.started_mono = None
        self.last_seen = None
        self.last_wall = None
        self.state = None
        self.source = None

    def _state(self, state):
        if self.state != state:
            log.info("Cloud session: %s", state)
            self.state = state

    def poll(self):
        snap = self.snapshot()
        now = self.clock()
        title = select_title(snap.windows, self.title, self.known) if snap.running else None
        source = "GeForce NOW window observation"
        if not title and snap.running and snap.log_title:
            title = snap.log_title
            source = "GeForce NOW log fallback (estimated)"
        if title:
            if title_key(title) != title_key(self.title):
                self.finish("game changed")
                self.title = title
                self.started_at = int(self.wall())
                self.started_mono = now
                self.source = source
            self.last_seen = now
            self.last_wall = int(self.wall())
            if self.source != source:
                self.source = "GeForce NOW window/log observation (estimated)"
            self._state(("observed game window: " if source.endswith("observation") else "observed game log fallback: ") + self.title)
            return self.title
        # Without a window or usable fallback, tolerate a short access interruption.
        # An explicit lobby with no fallback, or client exit, ends the session.
        if (self.title and snap.running and (not snap.readable or not snap.windows)
                and now - self.last_seen <= self.grace):
            self._state("temporarily unable to see active game window")
            return self.title
        self.finish("client closed" if not snap.running else "no active game window")
        if not snap.running:
            self._state("client closed")
        elif not snap.readable:
            self._state("window access unavailable; check macOS permissions if applicable")
        else:
            self._state("no unambiguous game window (lobby or minimized)")
        return None

    def finish(self, reason="app quit"):
        if not self.title:
            return
        record = {
            "game": self.title, "started_at_unix": self.started_at,
            "last_observed_at_unix": self.last_wall,
            "observed_seconds": max(0, int(self.last_seen - self.started_mono)),
            "source": self.source or "GeForce NOW observation",
            "end_reason": reason,
        }
        try:
            self.journal.parent.mkdir(parents=True, exist_ok=True)
            with self.journal.open("a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError:
            log.exception("Could not write local cloud session")
        self.title = self.started_at = self.started_mono = self.last_seen = self.last_wall = None
