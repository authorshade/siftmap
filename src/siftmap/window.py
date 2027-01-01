"""siftmap as a Windows program: its own window, no terminal."""

import ctypes
import logging
import secrets
import sys
import threading
import time
import webbrowser
import winreg

import uvicorn

from siftmap.cli import free_port
from siftmap.config import data_dir
from siftmap.server import create_app

TITLE = "siftmap"
WEBVIEW2 = r"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
ALREADY_EXISTS = 183
TURKISH = 0x1F

log = logging.getLogger(__name__)
user32 = ctypes.WinDLL("user32")
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


def main() -> None:
    # Kept until the process ends, a second start finds it and steps aside.
    mutex = kernel32.CreateMutexW(None, False, "siftmap-window")
    if mutex and ctypes.get_last_error() == ALREADY_EXISTS:
        _show_running_window()
        return
    _log_to_file()
    try:
        _run()
    except Exception as exc:
        log.exception("siftmap stopped")
        _message(
            f"siftmap could not start.\n\n{exc}\n\nDetails: {data_dir() / 'siftmap.log'}",
            f"siftmap açılamadı.\n\n{exc}\n\nAyrıntılar: {data_dir() / 'siftmap.log'}",
        )
        sys.exit(1)


def _run() -> None:
    token = secrets.token_urlsafe(24)
    port = free_port(8737)
    config = uvicorn.Config(
        create_app(token), host="127.0.0.1", port=port, log_level="warning", log_config=None
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        if not thread.is_alive():
            raise RuntimeError("The local server did not start")
        time.sleep(0.02)

    link = f"http://127.0.0.1:{port}/?token={token}"
    if _has_webview2():
        _open_window(link)
    else:
        webbrowser.open(link)
        _message(
            "siftmap is open in your browser.\n\nPress OK to quit siftmap.",
            "siftmap tarayıcında açıldı.\n\nsiftmap'i kapatmak için Tamam'a bas.",
        )
    # Lets a move or delete that is under way finish.
    server.should_exit = True
    thread.join(timeout=60)


def _open_window(link: str) -> None:
    import webview

    size = {"width": 1280, "height": 820, "min_size": (720, 520)}
    webview.create_window(TITLE, link, text_select=True, **size)
    # Not private, so the language and the last folder are remembered.
    webview.start(gui="edgechromium", private_mode=False, storage_path=str(data_dir() / "window"))


def _has_webview2() -> bool:
    """Part of Windows 11 and of most Windows 10 installs."""
    places = (
        (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\WOW6432Node\{WEBVIEW2}"),
        (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\{WEBVIEW2}"),
        (winreg.HKEY_CURRENT_USER, rf"Software\{WEBVIEW2}"),
    )
    for root, path in places:
        try:
            with winreg.OpenKey(root, path) as key:
                if winreg.QueryValueEx(key, "pv")[0] not in ("", "0.0.0.0"):
                    return True
        except OSError:
            continue
    return False


def _show_running_window() -> None:
    window = user32.FindWindowW(None, TITLE)
    if window:
        user32.ShowWindow(window, 9)  # SW_RESTORE
        user32.SetForegroundWindow(window)


def _log_to_file() -> None:
    """A windowed program has no stdout, and libraries that print would crash."""
    stream = open(data_dir() / "siftmap.log", "w", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = stream
    logging.basicConfig(stream=stream, level=logging.WARNING)


def _message(english: str, turkish: str) -> None:
    is_turkish = kernel32.GetUserDefaultUILanguage() & 0x3FF == TURKISH
    user32.MessageBoxW(None, turkish if is_turkish else english, TITLE, 0x40)
