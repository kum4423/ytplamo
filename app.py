#!/usr/bin/env python3
"""KoeMoji Translate: YouTube を再生しながら PLaMo 3 Translate で字幕・音声を翻訳する macOS アプリ。"""
import os
import sys
import threading
from pathlib import Path

# Finder から起動すると PATH に Homebrew が入らないので足す（ffmpeg / ffprobe / deno）
os.environ["PATH"] = os.pathsep.join(
    [os.environ.get("PATH", ""), "/opt/homebrew/bin", "/usr/local/bin"])
sys.path.insert(0, str(Path(__file__).resolve().parent))

import webview  # noqa: E402

from server import App, make_server  # noqa: E402

ICON_DIR = Path(__file__).resolve().parent / "web" / "icons"
BUNDLE = Path.home() / "Applications/KoeMoji.app"


def apply_icon(key):
    """Dock（起動中）と Finder のアプリアイコンを切り替える。"""
    try:
        from AppKit import NSApplication, NSImage, NSWorkspace
        from PyObjCTools import AppHelper
    except ImportError:
        return

    def run():  # AppKit はメインスレッドで呼ぶ
        image = NSImage.alloc().initWithContentsOfFile_(str(ICON_DIR / f"{key}.png"))
        if image is None:
            return
        NSApplication.sharedApplication().setApplicationIconImage_(image)
        if BUNDLE.exists() and not NSWorkspace.sharedWorkspace().setIcon_forFile_options_(image, str(BUNDLE), 0):
            print("[icon] Finder のアイコンを変更できませんでした", flush=True)

    AppHelper.callAfter(run)


class Api:
    """画面の JavaScript から呼ぶウィンドウ操作。"""

    def __init__(self, app):
        self._app = app
        self._window = None
        self._sub = None
        self._lock = threading.Lock()

    def set_subtitle_window(self, on):
        """字幕だけの、枠なしで常に手前のウィンドウを開閉する。"""
        with self._lock:
            if not on:
                if self._sub:
                    self._sub.destroy()
                return
            if self._sub:
                return
            box = self._app.settings()["subWindow"] or {}
            sub = webview.create_window(
                "KoeMoji 字幕", self._url + "sub.html", js_api=self,
                width=box.get("w", 820), height=box.get("h", 150), x=box.get("x"), y=box.get("y"),
                min_size=(320, 80), frameless=True, easy_drag=True, on_top=True,
                background_color="#121317")
            sub.events.moved += lambda x, y: self._remember(x=int(x), y=int(y))
            sub.events.resized += lambda w, h: self._remember(w=int(w), h=int(h))
            sub.events.closed += self._sub_closed
            self._sub = sub

    def _remember(self, **changes):
        box = {**(self._app.settings()["subWindow"] or {}), **changes}
        self._app.save_settings({"subWindow": box})

    def _sub_closed(self):
        self._sub = None
        try:
            self._window.evaluate_js("window.setDetached && window.setDetached(false)")
        except Exception:  # noqa: BLE001  本体を閉じている最中
            pass

    def _main_closed(self):
        if self._sub:
            self._sub.destroy()

    def toggle_fullscreen(self):
        self._window.toggle_fullscreen()


def main():
    data = Path.home() / "Library/Application Support/KoeMoji"
    app = App(data, Path.home() / "Downloads")
    srv = make_server(app)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    api = Api(app)
    api._url = f"http://127.0.0.1:{srv.server_port}/"
    api._window = webview.create_window(
        "KoeMoji", api._url, js_api=api,
        width=1200, height=760, min_size=(760, 500), text_select=True)
    api._window.events.closed += api._main_closed
    app.on_icon = apply_icon
    webview.start(lambda: apply_icon(app.settings()["icon"]))

    if app.job:
        app.job.cancel.set()
    srv.shutdown()


if __name__ == "__main__":
    main()
