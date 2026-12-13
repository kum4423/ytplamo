# ytplamo (macOS / Apple Silicon)

YouTubeを再生しながら、PLaMo 3 Translateで翻訳した字幕を表示するアプリです。

## インストール

```bash
brew install python@3.12 ffmpeg deno
git clone https://github.com/kum4423/ytplamo.git
cd ytplamo
bash install.sh
open ~/Applications/ytplamo.app
```

更新するときは `git pull` してから `bash install.sh` です（yt-dlp も新しくなります）。
初回の再生時に翻訳モデル（字幕の無い動画では Whisper も）をダウンロードします。

## 使い方
- URLを貼り付けて Enter
- 字幕はアプリのウィンドウ内のどこへでもドラッグできます（ダブルクリックで元の位置へ）
- 「字幕を別ウィンドウに」で、字幕を画面の好きな場所へ置けます（常に手前、端をドラッグでサイズ変更）。
  本体ウィンドウは最小化せずに開いておいてください。他のアプリのフルスクリーン上には出ません
- 上の「字幕翻訳 / 音声翻訳」で切り替え。音声翻訳は字幕を使わず、Whisperで文字起こしして翻訳します
  （字幕翻訳でも、字幕が無い動画は自動で音声から翻訳します）
- 右の一覧を押すと、その位置から再生
- 「SRTで保存」はダウンロードフォルダに保存
- 「大きく表示」で全画面（Esc で戻る。動画をクリックした直後は、下の「元の表示に戻す」を使う）
- 外観はシステム / ライト / ダーク

## うまくいかないとき
- ログ: `~/Library/Logs/ytplamo.log`
- ターミナルから直接起動すると、エラーがその場で見えます:
  `"$HOME/Library/Application Support/ytplamo/venv/bin/python" "$HOME/Library/Application Support/ytplamo/app/app.py"`
- 画面だけ確認（モデル不要）: `python3 server.py --mock` を実行して http://127.0.0.1:8765/ を開く

## 制限
- 投稿者が埋め込みを禁止している動画は、アプリ内で再生できません
- ライブ配信は未対応
- 字幕の無い動画は20秒ごとに文字起こしするため、境目で文が切れることがあります
- Dock上の表示名やアイコンが Python のものになることがあります

## アンインストール
`~/Applications/ytplamo.app` と `~/Library/Application Support/ytplamo` を削除します。
モデルは `~/.cache/huggingface/hub` にあります。

## ライセンス
翻訳モデルは PLaMo Community License です。商用利用する場合は条件を確認してください。
モデル付属のコードを実行する設定（trust_remote_code）で読み込みます。
