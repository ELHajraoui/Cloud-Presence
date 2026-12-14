"""Observe actual GFN-owned windows, not synthetic game processes.

The local journal records observed cloud-window time, not Discord-verified playtime.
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


# Read all windows instead of returning the first window of the first process.
# Names are taken exclusively from the actual GFN processes.
MAC_SCRIPT = '''
tell application "System Events"
    set titles to {}
    set gfnProcesses to every process whose name contains "GeForce"
    repeat with p in gfnProcesses
        try
            set processName to name of p
            if processName is in {"GeForceNOW", "GeForce NOW", "NVIDIA GeForce NOW", "GeForceNOWStreamer", "GeForce NOW Streamer"} then
                set windowsList to every window of p
                repeat with w in windowsList
                    try
                        set t to name of w
                        if t is not missing value and t is not "" then set end of titles to t as text
                    end try
                end repeat
            end if
        end try
    end repeat
    set AppleScript's text item delimiters to linefeed
    return titles as text
end tell
'''


def mac_snapshot():
    if not _gfn_pids():
        return Snapshot(False)
    try:
        result = subprocess.run(["/usr/bin/osascript", "-e", MAC_SCRIPT],
                                capture_output=True, text=True, timeout=4)
        if result.returncode:
            return Snapshot(True, readable=False)
        return Snapshot(True, tuple(Window(t) for t in result.stdout.splitlines() if t.strip()))
    except (OSError, subprocess.TimeoutExpired):
        return Snapshot(True, readable=False)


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

    def _state(self, state):
        if self.state != state:
            log.info("Cloud session: %s", state)
            self.state = state

    def poll(self):
        snap = self.snapshot()
        now = self.clock()
        title = select_title(snap.windows, self.title, self.known) if snap.running else None
        if title:
            if title_key(title) != title_key(self.title):
                self.finish("game changed")
                self.title = title
                self.started_at = int(self.wall())
                self.started_mono = now
            self.last_seen = now
            self.last_wall = int(self.wall())
            self._state("observed game window: " + self.title)
            return self.title
        # No window or failed permission query: brief grace, not stale log reuse.
        # An explicit lobby window or client exit ends the session immediately.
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
            "source": "GeForce NOW window observation",
            "end_reason": reason,
        }
        try:
            self.journal.parent.mkdir(parents=True, exist_ok=True)
            with self.journal.open("a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError:
            log.exception("Could not write local cloud session")
        self.title = self.started_at = self.started_mono = self.last_seen = self.last_wall = None
