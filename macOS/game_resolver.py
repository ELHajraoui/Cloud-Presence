"""Game title matching and non-blocking retries for the Windows launcher."""
import logging
import queue
import re
import threading
import time
import unicodedata

log = logging.getLogger("geforce_presence")
# The upstream v3.3.5 database lists the base game with this Discord ID.
# Steam's official listing confirms that the YoRHa edition uses AppID 524220.
NIER = {"client_id": "363425276300099584", "steam_appid": 524220,
        "executable_path": "nierautomata.exe", "image": "steam"}


def normalize(title):
    title = str(title or "").translate(str.maketrans("", "", "®™©"))
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", title).casefold()))


def title_key(title):
    return normalize(title).replace(" ", "")


NIER_KEYS = {title_key(t) for t in ("NieR:Automata", "NieR: Automata Game of the YoRHa Edition")}


def valid_id(value):
    return str(value or "").isdigit() and int(value) > 0


def unique_match(matches):
    matches = [m for m in matches if valid_id(m.get("client_id"))]
    ids = {str(m["client_id"]) for m in matches}
    return matches[0] if len(ids) == 1 else None


def match_apps(title, apps):
    """Only accept unambiguous names/aliases (never a different sequel)."""
    key = title_key(title)
    if not key:
        return None
    matches = []
    for app in apps:
        if not isinstance(app, dict):
            continue
        names = [app.get("name"), *(app.get("aliases") or [])]
        if not any(title_key(n) == key for n in names):
            continue
        if not valid_id(app.get("id")):
            continue
        exe = next((e.get("name") for e in app.get("executables") or []
                    if e.get("os") == "win32" and e.get("name")), "")
        matches.append({"client_id": str(app["id"]), "executable_path": exe})
    return unique_match(matches)


class GameResolver:
    def __init__(self, games, persist, lookup, clock=time.monotonic, start_worker=None):
        self.games = games
        self.persist = persist
        self.lookup = lookup
        self.clock = clock
        self.start_worker = start_worker or self._start_thread
        self.results = queue.SimpleQueue()
        self.pending = None
        self.retry = {}
        self.index = {}
        for name, item in games.items():
            if isinstance(item, dict) and valid_id(item.get("client_id")):
                self.index.setdefault(title_key(name), []).append(item)
                if item.get("name") and title_key(item["name"]) != title_key(name):
                    self.index.setdefault(title_key(item["name"]), []).append(item)

    @staticmethod
    def _start_thread(fn):
        threading.Thread(target=fn, daemon=True, name="game-match").start()

    def _save_match(self, title, match):
        entry = self.games.setdefault(title, {})
        changed = False
        for field, value in match.items():
            if value and (not entry.get(field) or (field == "client_id" and not valid_id(entry.get(field)))):
                entry[field] = value
                changed = True
        if changed:
            self.index.setdefault(title_key(title), []).append(entry)
            try:
                self.persist(self.games)
            except Exception:
                log.exception("Could not persist game mapping")
            log.info("Resolved game: %s (Discord ID: %s)", title, entry.get("client_id"))
        return {**entry, "name": title}

    def _drain(self):
        while True:
            try:
                title, match = self.results.get_nowait()
            except queue.Empty:
                return
            self.pending = None
            if match and valid_id(match.get("client_id")):
                self._save_match(title, match)
                self.retry.pop(title_key(title), None)
            else:
                key = title_key(title)
                attempts = self.retry.get(key, (0, 0))[0] + 1
                delay = min(300, 60 * 2 ** min(attempts - 1, 3))
                self.retry[key] = (attempts, self.clock() + delay)
                log.info("No unique Discord match for %s; retry in %ss while active", title, delay)

    def resolve(self, title):
        self._drain()
        key = title_key(title)
        if not key or key in {"games", "geforcenow", "nvidiageforcenow"}:
            return None
        direct = self.games.get(title) or {}
        if key in NIER_KEYS:
            # Explicitly resolve this known edition even with a stale, incomplete config.
            return self._save_match(title, NIER)
        if valid_id(direct.get("client_id")):
            return {**direct, "name": title}
        match = unique_match(self.index.get(key, []))
        if match:
            return self._save_match(title, match)
        if self.pending is None and self.clock() >= self.retry.get(key, (0, 0))[1]:
            self.pending = title
            def worker():
                try:
                    result = self.lookup(title)
                except Exception:
                    log.exception("Discord game lookup failed for %s", title)
                    result = None
                self.results.put((title, result))
            try:
                self.start_worker(worker)
            except Exception:
                self.pending = None
                raise
        return None
