"""アプリ内の画面と API を 127.0.0.1 で配信する。

画面を http で配信するのは、YouTube の埋め込みプレーヤーが Referer を必要とするため。
"""
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from engine import DST_LANGS, MODELS, SRC_LANGS, Engine, Job

WEB = Path(__file__).resolve().parent / "web"
STATIC = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css"),
          "/sub.html": ("sub.html", "text/html"), "/sub.js": ("sub.js", "text/javascript")}
ICONS = ("A1", "A2", "A3", "A4", "A5", "A6", "B", "C", "D")
STATIC.update({f"/icons/{k}.png": (f"icons/{k}.png", "image/png") for k in ICONS})
VID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
DEFAULTS = {"theme": "system", "src": "en", "target": "ja", "model": "2b", "bilingual": False,
            "fontSize": 24, "pos": {"x": 0.5, "y": 0.82}, "sidebar": True, "mode": "subs", "icon": "A5", "subWindow": None}


def srt_time(t):
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def to_srt(cues, bilingual):
    out = []
    for i, c in enumerate(sorted(cues, key=lambda c: c["s"]), 1):
        body = f"{c['t']}\n{c['o']}" if bilingual else c["t"]
        out.append(f"{i}\n{srt_time(c['s'])} --> {srt_time(max(c['e'], c['s'] + 0.5))}\n{body}\n")
    return "\n".join(out)


class App:
    def __init__(self, data_dir, export_dir, mock=False):
        self.engine = Engine(mock)
        self.settings_file = Path(data_dir) / "settings.json"
        self.export_dir = Path(export_dir)
        self.job = None
        self.on_icon = None  # アイコン変更をアプリ側へ伝える
        self.now = {"text": "", "orig": ""}  # 別ウィンドウに出す今の字幕
        self.lock = threading.Lock()

    def settings(self):
        try:
            saved = json.loads(self.settings_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = {}
        s = {**DEFAULTS, **{k: v for k, v in saved.items() if k in DEFAULTS}}
        if s["icon"] not in ICONS:
            s["icon"] = DEFAULTS["icon"]
        return s

    def save_settings(self, changes):
        with self.lock:
            s = {**self.settings(), **{k: v for k, v in changes.items() if k in DEFAULTS}}
            self.settings_file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.settings_file.with_suffix(".tmp")
            tmp.write_text(json.dumps(s), encoding="utf-8")
            tmp.replace(self.settings_file)
        return s

    def start(self, vid, src, target, model, pos, mode="subs"):
        with self.lock:
            j = self.job
            if j and j.key == (vid, src, target, model, mode) and j.status != "error":
                j.pos = pos
                return j
            if j:
                j.cancel.set()
            self.job = Job(self.engine, vid, src, target, model, pos, mode)
            return self.job

    def export(self, vid):
        j = self.job
        if not j or j.vid != vid or not j.cues:
            raise ValueError("保存できる字幕がまだありません")
        self.export_dir.mkdir(parents=True, exist_ok=True)
        path = self.export_dir / f"ytplamo-{vid}.{j.target}.srt"
        n = 2
        while path.exists():
            path = self.export_dir / f"ytplamo-{vid}.{j.target} ({n}).srt"
            n += 1
        with j.lock:
            cues = list(j.cues)
        path.write_text(to_srt(cues, self.settings()["bilingual"]), encoding="utf-8")
        return {"path": str(path), "complete": j.status == "done"}


def make_server(app, port=0):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, body, code=200, ctype="application/json"):
            if not isinstance(body, bytes):
                body = json.dumps(body, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _local(self):
            # DNS リバインディング対策
            return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

        def _allowed(self):
            # 他のサイトからの呼び出しを弾く（独自ヘッダーは画面側だけが付けられる）
            if self._local() and self.headers.get("X-Ytplamo") == "1":
                return True
            self._send({"error": "forbidden"}, 403)
            return False

        def do_GET(self):
            u = urlparse(self.path)
            if u.path in STATIC and self._local():
                name, ctype = STATIC[u.path]
                return self._send((WEB / name).read_bytes(), ctype=ctype)
            if not self._allowed():
                return
            q = parse_qs(u.query)
            if u.path == "/api/settings":
                return self._send(app.settings())
            if u.path == "/api/now":
                return self._send({**app.now, "fontSize": app.settings()["fontSize"]})
            if u.path == "/api/cues":
                j = app.job
                if not j or j.vid != q.get("v", [""])[0]:
                    return self._send({"status": "none", "n": 0, "cues": []})
                try:
                    job_id, after = int(q.get("job", ["0"])[0]), max(0, int(q.get("after", ["0"])[0]))
                except ValueError:
                    job_id, after = 0, 0
                return self._send(j.snapshot(after if job_id == j.id else 0))
            self._send({"error": "not found"}, 404)

        def do_POST(self):
            if not self._allowed():
                return
            try:
                n = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(n) or b"{}")
                pos = max(0.0, float(body.get("t", 0)))
            except (ValueError, TypeError, AttributeError):
                return self._send({"error": "bad request"}, 400)
            path = urlparse(self.path).path
            vid = str(body.get("vid", ""))
            if path == "/api/settings":
                if "icon" in body and body["icon"] not in ICONS:
                    return self._send({"error": "bad params"}, 400)
                saved = app.save_settings(body)
                if "icon" in body and app.on_icon:
                    app.on_icon(saved["icon"])
                return self._send(saved)
            if path == "/api/now":
                app.now = {k: str(body.get(k, ""))[:2000] for k in ("text", "orig")}
                return self._send({"ok": True})
            if path == "/api/start":
                s = app.settings()
                src, target, model = (body.get(k, s[k]) for k in ("src", "target", "model"))
                mode = body.get("mode", s["mode"])
                if not (mode in ("subs", "audio") and VID_RE.match(vid) and src in SRC_LANGS and target in DST_LANGS and model in MODELS):
                    return self._send({"error": "bad params"}, 400)
                return self._send({"job": app.start(vid, src, target, model, pos, mode).id})
            if path == "/api/seek":
                if app.job and app.job.vid == vid:
                    app.job.pos = pos
                return self._send({"ok": True})
            if path == "/api/export":
                try:
                    return self._send(app.export(vid))
                except (ValueError, OSError) as ex:
                    return self._send({"error": str(ex)}, 400)
            self._send({"error": "not found"}, 404)

    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    srv.daemon_threads = True
    return srv


if __name__ == "__main__":  # 動作確認用: python server.py --mock
    import argparse
    import tempfile
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--mock", action="store_true", help="モデルと YouTube からの取得を使わない")
    ap.add_argument("--data", default=tempfile.mkdtemp(prefix="ytplamo_data_"))
    a = ap.parse_args()
    print(f"http://127.0.0.1:{a.port}/  (mock={a.mock})", flush=True)
    make_server(App(a.data, a.data, a.mock), a.port).serve_forever()
