"""Minimal macOS tray around the original GeForce NOW Rich Presence engine.
Requires no standalone Python installation once frozen with PyInstaller.
"""
import logging
import os
import shutil
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from types import SimpleNamespace

# The helper must enter before importing Qt or acquiring the menu-bar lock.
if len(sys.argv) == 3 and sys.argv[1] == "--rpc-worker":
    from cloud_rpc import worker_main
    sys.exit(worker_main(sys.argv[2]))

if len(sys.argv) == 3 and sys.argv[1] == "--discord-isolation-probe":
    from gfn_isolation import probe
    sys.exit(probe(sys.argv[2]))

from PyQt5.QtCore import QLockFile, QTimer, Qt, QUrl
from PyQt5.QtGui import QColor, QDesktopServices, QIcon, QPainter, QPixmap
from PyQt5.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

def main():
    # Redirect persistent files away from the signed application bundle.
    from src.core import utils
    data = Path.home() / "Library" / "Application Support" / "Cloud Presence Original"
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
    # Use the ORIGINAL detector, game matching, RPC connection, and update loop.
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
        def update_presence(self, game_info):
            if game_info and (not game_info.get("client_id") or str(game_info.get("name", "")).lower() in ("geforce now", "nvidia geforce now", "games")):
                if game_info.get("name") and not game_info.get("client_id"):
                    self._ensure_discord_match(game_info["name"])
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
    from gfn_isolation import launch_isolated
    isolation = menu.addAction("Launch GeForce NOW — hide native Discord activity (experimental)")
    isolated_child = None
    def launch_private_gfn():
        nonlocal isolated_child
        try:
            # Reap an exited child before scanning the process table.
            if isolated_child is not None and isolated_child.poll() is not None:
                isolated_child = None
            isolated_child = launch_isolated(logger)
            tray.showMessage("Cloud Presence", "GeForce NOW isolation requested. Discord stays open.")
            launched = isolated_child
            def check_launch():
                if launched is not isolated_child:
                    return
                code = launched.poll()
                if code not in (None, 0):
                    logger.warning("Isolated GeForce NOW launch exited: %s", code)
                    QMessageBox.warning(None, "GeForce NOW isolation",
                        "GeForce NOW exited during the isolated launch. You can open the original app normally.")
            QTimer.singleShot(3000, check_launch)
            def reap_child():
                nonlocal isolated_child
                if launched is not isolated_child:
                    return
                if launched.poll() is None:
                    QTimer.singleShot(5000, reap_child)
                else:
                    isolated_child = None
            QTimer.singleShot(5000, reap_child)
        except Exception as exc:
            logger.warning("GeForce NOW isolation not applied: %s", exc)
            QMessageBox.warning(None, "GeForce NOW isolation", str(exc))
    isolation.triggered.connect(launch_private_gfn)
    menu.addSeparator()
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
        else:
            text = "Waiting for a GeForce NOW game"
        status.setText(text)
        tray.setToolTip(text)
    manager.presence_updated.connect(update_status)
    app.aboutToQuit.connect(manager.stop_monitoring)
    app.aboutToQuit.connect(lock.unlock)
    manager.start_monitoring()
    QTimer.singleShot(1000, manager.check_presence)
    logger.info("Cloud Presence Original started; engine v3.3.5; IPC worker v2; optional GeForce NOW isolation v2; promotional buttons disabled.")
    return app.exec_()

if __name__ == "__main__":
    sys.exit(main())
