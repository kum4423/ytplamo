"""字幕の取得・文字起こし・翻訳。

MLX の処理（モデル読み込み・翻訳・Whisper）は、すべて 1 本の専用スレッドで実行する。
スレッドをまたいだモデル利用のエラーと、GPU/メモリの取り合いを避けるため。
"""
import html
import inspect
import itertools
import math
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

MODELS = {s: f"pfnet/plamo-3-translate-{s}-MLX-4bit" for s in ("0.8b", "2b", "8b")}
WHISPER_REPO = "mlx-community/whisper-large-v3-turbo"
SRC_LANGS = {"auto", "en", "zh", "ko", "fr", "de", "es", "ru", "it", "pt", "id", "vi", "th", "ar"}
DST_LANGS = {"ja", "en", "zh", "ko"}
PLAMO_CODE = {"zh": "zh-hans"}
CHUNK = 20  # 文字起こしの単位（秒）
MAX_FAILURES = 3

SENT_END = re.compile(r'[.!?。！？…]["”’)]?$')
TAG = re.compile(r"<[^>]+>")
YTDLP = [sys.executable, "-m", "yt_dlp", "--no-playlist"]


# ---------------------------------------------------------------- 字幕
def parse_ts(s):
    p = s.replace(",", ".").split(":")
    h = int(p[-3]) if len(p) > 2 else 0
    return h * 3600 + int(p[-2]) * 60 + float(p[-1])


def parse_vtt(path, auto):
    cues, prev = [], None
    for block in re.split(r"\n\s*\n", Path(path).read_text(encoding="utf-8")):
        lines = block.strip().splitlines()
        idx = next((i for i, l in enumerate(lines) if "-->" in l), None)
        if idx is None:
            continue
        a, b = [x.strip().split(" ")[0] for x in lines[idx].split("-->")]
        body = [html.unescape(TAG.sub("", l)).strip() for l in lines[idx + 1:]]
        body = [l for l in body if l]
        if not body:
            continue
        # 自動字幕は「前の行 + 新しい行」のローリング形式なので最後の行だけ使う
        text = body[-1] if auto else " ".join(body)
        if text == prev:
            continue
        prev = text
        cues.append([parse_ts(a), parse_ts(b), text])
    for i in range(len(cues) - 1):
        cues[i][1] = min(cues[i][1], cues[i + 1][0])
    return cues


def fetch_subs(url, lang, workdir):
    """手動字幕 → 自動字幕の順に探す。無ければ None。"""
    for auto in (False, True):
        for f in workdir.glob("subs*"):
            f.unlink()
        subprocess.run(
            YTDLP + ["--skip-download", "--sub-format", "vtt", "--sub-langs", f"{lang},{lang}-orig",
                     "--write-auto-subs" if auto else "--write-subs", "-o", str(workdir / "subs"), url],
            stdout=subprocess.DEVNULL, timeout=120)
        files = sorted(workdir.glob("subs*.vtt"))
        if files:
            pick = next((f for f in files if f.name.endswith(f".{lang}.vtt")), files[0])
            cues = parse_vtt(pick, auto)
            if cues:
                return cues
    return None


def merge_units(cues, max_chars=220, max_gap=1.5):
    cur = None
    for s, e, t in cues:
        if cur and (s - cur[1] > max_gap or len(cur[2]) + len(t) > max_chars):
            yield tuple(cur)
            cur = None
        if cur:
            cur[1] = e
            cur[2] += " " + t
        else:
            cur = [s, e, t]
        if SENT_END.search(t):
            yield tuple(cur)
            cur = None
    if cur:
        yield tuple(cur)


# ---------------------------------------------------------------- MLX
class Engine:
    def __init__(self, mock=False):
        self.mock = mock
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mlx")
        self._loaded = None  # (size, model, tokenizer)  専用スレッドからのみ触る

    def _run(self, fn, *args):
        return self._pool.submit(fn, *args).result()

    def load(self, size):
        if not self.mock:
            self._run(self._load, size)

    def translate(self, text, size, src, target):
        if self.mock:
            time.sleep(0.05)
            return "【訳】" + text
        return self._run(self._translate, text, size, src, target)

    def transcribe(self, wav, lang):
        return self._run(self._transcribe, wav, lang)

    def _load(self, size):
        if self._loaded and self._loaded[0] == size:
            return self._loaded[1:]
        import mlx.core as mx
        from mlx_lm import load
        self._loaded = None  # 複数サイズを同時に載せない
        mx.clear_cache()
        kwargs = {"tokenizer_config": {"trust_remote_code": True}}
        if "trust_remote_code" in inspect.signature(load).parameters:
            kwargs["trust_remote_code"] = True
        print(f"[model] {MODELS[size]} を読み込み中", flush=True)
        model, tok = load(MODELS[size], **kwargs)
        self._loaded = (size, model, tok)
        return model, tok

    def _translate(self, text, size, src, target):
        from mlx_lm import generate
        from mlx_lm.sample_utils import make_sampler
        model, tok = self._load(size)
        extra = {"target_lang": PLAMO_CODE.get(target, target)}
        if src != "auto":
            extra["source_lang"] = PLAMO_CODE.get(src, src)
        prompt = tok.apply_chat_template(
            [{"role": "user", "content": text}],
            add_generation_prompt=True, tokenize=False, **extra)
        out = generate(model, tok, prompt=prompt, max_tokens=512, sampler=make_sampler(temp=0))
        return out.split("<|plamo:")[0].strip()

    def _transcribe(self, wav, lang):
        import mlx_whisper
        return mlx_whisper.transcribe(
            str(wav), path_or_hf_repo=WHISPER_REPO,
            language=None if lang == "auto" else lang,
            condition_on_previous_text=False)["segments"]


# ---------------------------------------------------------------- 1 本の動画の翻訳
_job_ids = itertools.count(1)


class Job:
    def __init__(self, engine, vid, src, target, model, pos, mode="subs"):
        self.engine = engine
        self.vid, self.src, self.target, self.model = vid, src, target, model
        self.mode = mode  # "subs": 字幕を翻訳 / "audio": 音声を翻訳
        self.key = (vid, src, target, model, mode)
        self.id = next(_job_ids)
        self.pos = pos
        self.cues = []
        self.status, self.error = "starting", None
        self.source = None  # "subs" | "audio"
        self.cancel = threading.Event()
        self.lock = threading.Lock()
        self.work = Path(tempfile.mkdtemp(prefix="ytplamo_"))
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def snapshot(self, after=0):
        with self.lock:
            return {"job": self.id, "status": self.status, "error": self.error, "source": self.source,
                    "n": len(self.cues), "cues": self.cues[after:]}

    def pick(self, pending):
        """再生位置を含む／それ以降で、最も早いものから処理する。"""
        ahead = [k for k, (_, e) in pending.items() if e > self.pos]
        return min(ahead or pending, key=lambda k: pending[k][0])

    def translate_unit(self, s, e, text):
        if self.cancel.is_set():
            return
        ja = self.engine.translate(text, self.model, self.src, self.target)
        with self.lock:
            self.cues.append({"s": round(s, 2), "e": round(e, 2), "t": ja, "o": text})

    def download_audio(self, url):
        r = subprocess.run(
            YTDLP + ["--match-filters", "!is_live", "-f", "bestaudio/best",
                     "-o", str(self.work / "audio.%(ext)s"), url],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, timeout=1800)
        audio = next((f for f in self.work.glob("audio.*") if f.suffix != ".part"), None)
        if r.returncode or not audio:
            last = (r.stderr.strip().splitlines() or ["ライブ配信は未対応です"])[-1]
            raise RuntimeError(f"音声を取得できませんでした: {last[:200]}")
        return audio

    def probe_duration(self, audio):
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                              "-of", "default=nw=1:nk=1", str(audio)],
                             check=True, capture_output=True, text=True).stdout
        return float(out.strip())

    def transcribe_chunk(self, audio, idx):
        start = idx * CHUNK
        wav = self.work / f"c{idx}.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(start), "-t", str(CHUNK),
                        "-i", str(audio), "-ar", "16000", "-ac", "1", str(wav)], check=True)
        segments = self.engine.transcribe(wav, self.src)
        wav.unlink(missing_ok=True)
        return [(g["start"] + start, g["end"] + start, g["text"].strip())
                for g in segments if g["text"].strip()]

    def prepare(self):
        """(pending, 処理関数) を返す。"""
        url = f"https://www.youtube.com/watch?v={self.vid}"
        cues = None
        if self.engine.mock:
            self.mock_source = "audio" if self.mode == "audio" else "subs"
            cues = [[i * 3.0, i * 3.0 + 2.8, f"Sentence number {i}."] for i in range(40)]
        elif self.mode == "subs" and self.src != "auto":
            self.status = "fetching_subs"
            cues = fetch_subs(url, self.src, self.work)

        if cues:
            self.source = self.mock_source if self.engine.mock else "subs"
            units = list(merge_units(cues))
            return ({i: (u[0], u[1]) for i, u in enumerate(units)},
                    lambda i: self.translate_unit(*units[i]))

        self.source = "audio"
        self.status = "downloading_audio"
        audio = self.download_audio(url)
        n = math.ceil(self.probe_duration(audio) / CHUNK)

        def proc(i):
            for unit in merge_units(self.transcribe_chunk(audio, i)):
                self.translate_unit(*unit)

        return {i: (i * CHUNK, (i + 1) * CHUNK) for i in range(n)}, proc

    def run(self):
        try:
            self.status = "loading_model"
            self.engine.load(self.model)
            if self.cancel.is_set():
                return
            pending, proc = self.prepare()
            self.status = "translating"
            failures = 0
            while pending and not self.cancel.is_set():
                k = self.pick(pending)
                pending.pop(k)
                try:
                    proc(k)
                    failures = 0
                except Exception as ex:  # noqa: BLE001  1件の失敗では止めない
                    failures += 1
                    print(f"[warn] item {k}: {ex!r}", flush=True)
                    if failures >= MAX_FAILURES or not (pending or self.cues):
                        raise
            if not self.cancel.is_set():
                self.status = "done"
        except Exception as ex:  # noqa: BLE001
            self.status, self.error = "error", str(ex)[:300]
            print(f"[error] {ex!r}", flush=True)
        finally:
            shutil.rmtree(self.work, ignore_errors=True)
