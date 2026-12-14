"""Minimal Windows tray around the original GeForce NOW Rich Presence engine.
Requires no standalone Python installation once frozen with PyInstaller.
"""
import logging
import os
import shutil
import sys
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path
from types import SimpleNamespace
from game_resolver import GameResolver, match_apps, title_key
from cloud_session import CloudSession

from PyQt5.QtCore import QLockFile, QTimer, Qt, QUrl
from PyQt5.QtGui import QColor, QDesktopServices, QIcon, QPainter, QPixmap
from PyQt5.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

def main():
    # Redirect persistent files away from the signed application bundle.
    from src.core import utils
    data = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "CloudPresence" / "Data"
    data.mkdir(parents=True, exist_ok=True)
    bundled_config = utils.CONFIG_DIR
    config = data / "config"
    config.mkdir(exist_ok=True)
    for name in ("games_config_merged.json", "games_config_merged_backup.json", "discord_apps_cache.json", "discord_apps_cache_backup.json"):
        source = bundled_config / name
        dest = config / name
        if source.is_file() and not dest.exists():
            shutil.copyfile(source, dest)
    utils.CONFIG_DIR = config
    utils.USER_DATA_DIR = data
    utils.LOGS_DIR = data / "logs"
    utils.LOGS_DIR.mkdir(exist_ok=True)
    utils.LOG_FILE = utils.LOGS_DIR / "cloud_presence.log"
    utils.DISCORD_CACHE_PATH = config / "discord_apps_cache.json"
    utils.ENV_PATH = data / ".env"
    logger = logging.getLogger("geforce_presence")
    logger.setLevel(logging.DEBUG)
    handler = RotatingFileHandler(str(utils.LOG_FILE), maxBytes=2*1024*1024, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    logger.addHandler(handler)

    from src.core.config_manager import ConfigManager
    from src.core.presence_manager import PresenceManager
    from src.core.app_launcher import AppLauncher
    AppLauncher.launch_discord = staticmethod(lambda: None)
    # Use the original window detector and RPC loop, with local-first matching.
    # Disable unrelated fake processes, quests and Steam account access.
    class GameOnlyPresence(PresenceManager):
        def cleanup_all_fake_processes(self):
            pass
        def close_fake_executable(self):
            pass
        def launch_fake_executable(self, *args, **kwargs):
            pass
        def check_quests(self):
            pass
        def resolve_detected_game(self, title):
            return self.resolver.resolve(title)
        def find_active_game(self):
            title = self.cloud_session.poll()
            self.cloud_session_start_time = self.cloud_session.started_at
            return self.resolver.resolve(title) if title else None

        def lookup_discord_game(self, title):
            # Runs in the resolver's single background worker, never in Qt's loop.
            cache = utils.safe_json_load(utils.DISCORD_CACHE_PATH) or {}
            matched = match_apps(title, cache.get("apps", []))
            if matched:
                return matched
            # Refresh at most once every 15 minutes; reuse the cache otherwise.
            now = time.monotonic()
            last = getattr(self, "_last_match_refresh", None)
            if last is None or now - last >= 900:
                self._last_match_refresh = now
                return match_apps(title, self._fetch_discord_apps_cached(force_download=True))
            return None
        def update_presence(self, game_info):
            if game_info and (not game_info.get("client_id") or str(game_info.get("name", "")).lower() in ("geforce now", "nvidia geforce now", "games")):
                game_info = None
            if game_info:
                game_info = dict(game_info)
                # Strip custom state/names from the mapping too.
                for field in ("custom_details", "custom_state", "custom_party_size_current", "custom_party_size_max", "party_size", "max_party_size"):
                    game_info.pop(field, None)
            super().update_presence(game_info)

    app = QApplication(sys.argv)
    app.setApplicationName("Cloud Presence")
    app.setQuitOnLastWindowClosed(False)
    lock = QLockFile(str(data / "running.lock"))
    if not lock.tryLock(0):
        return 0
    cfg = ConfigManager(config / "config_path.txt")
    cfg.app_settings.update(show_lobby_status=False, get_cookie_on_launch=False)
    # Preserve the known working upstream application ID for this game.
    cfg.games_config.setdefault("Where Winds Meet", {}).update({
        "client_id": "1437509662303059998", "steam_appid": "3564740", "image": "steam",
    })
    for game in cfg.games_config.values():
        for field in ("custom_details", "custom_state", "custom_party_size_current", "custom_party_size_max", "party_size", "max_party_size"):
            game.pop(field, None)
    texts = utils.load_locale("en")
    manager = GameOnlyPresence("1095416975028650046", cfg.get_game_mapping(),
                               SimpleNamespace(env_cookie=None), "", texts,
                               config_manager=cfg, update_interval=10)
    manager.resolver = GameResolver(manager.games_map,
                                    lambda games: utils.save_json(games, config / "games_config_merged.json"),
                                    manager.lookup_discord_game)
    history = data / "session_history.jsonl"
    manager.cloud_session = CloudSession(history, known=lambda title: title_key(title) in manager.resolver.index)
    # SteamScraper has no URL or cookie; return None without an account request.
    manager.scraper.get_rich_presence = lambda: (None, None)

    pixmap = QPixmap(32, 32)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor("#80bd93"))
    painter.drawEllipse(3, 3, 26, 26)
    painter.setBrush(QColor("#173827"))
    painter.drawEllipse(10, 10, 12, 12)
    painter.end()
    tray = QSystemTrayIcon(QIcon(pixmap), app)
    menu = QMenu()
    status = menu.addAction("Waiting for a GeForce NOW game")
    status.setEnabled(False)
    menu.addSeparator()
    # A normal, per-user Windows startup shortcut; no admin rights or registry changes.
    import winshell
    startup_link = Path(winshell.startup()) / "Cloud Presence.lnk"
    startup = menu.addAction("Start with Windows")
    startup.setCheckable(True)
    startup.setChecked(startup_link.is_file())
    def set_startup(enabled):
        try:
            if enabled:
                from win32com.client import Dispatch
                exe = Path(sys.executable)
                shell = Dispatch("WScript.Shell")
                shortcut = shell.CreateShortcut(str(startup_link))
                shortcut.TargetPath = str(exe)
                shortcut.WorkingDirectory = str(exe.parent)
                shortcut.Description = "Cloud Presence"
                shortcut.Save()
            elif startup_link.exists():
                startup_link.unlink()
        except Exception:
            logger.exception("Could not update startup shortcut")
            QMessageBox.warning(None, "Cloud Presence", "Could not change startup. See the log.")
        startup.setChecked(startup_link.is_file())
    startup.triggered.connect(set_startup)
    def open_history():
        if not history.exists():
            QMessageBox.information(None, "Local session history", "No completed Cloud Presence sessions recorded yet.")
        else:
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(history))):
                QMessageBox.information(None, "Local session history", str(history))
    menu.addAction("Open local session history", open_history)
    menu.addAction("Open log", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(utils.LOG_FILE))))
    menu.addAction("Quit Cloud Presence", app.quit)
    tray.setContextMenu(menu)
    tray.setToolTip("Cloud Presence")
    tray.show()

    def update_status(state, message, connected, gfn_running):
        game = manager.last_game
        if game and connected:
            text = "Playing: " + str(game.get("name", "Unknown"))
        elif game:
            text = "Waiting for Discord"
        elif manager.cloud_session.title:
            text = "Detected: " + manager.cloud_session.title + " (matching Discord)"
        else:
            text = "Waiting for a GeForce NOW game"
        status.setText(text)
        tray.setToolTip(text)
    manager.presence_updated.connect(update_status)
    app.aboutToQuit.connect(manager.cloud_session.finish)
    app.aboutToQuit.connect(manager.stop_monitoring)
    app.aboutToQuit.connect(lock.unlock)
    manager.start_monitoring()
    QTimer.singleShot(1000, manager.check_presence)
    logger.info("Cloud Presence Original started; engine v3.3.5; Windows game resolver v2; session detector v3; local session journal; promotional buttons disabled.")
    return app.exec_()

if __name__ == "__main__":
    sys.exit(main())
