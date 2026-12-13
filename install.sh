#!/bin/bash
# ytplamo を ~/Applications/ytplamo.app としてインストールする。更新も同じコマンド。
set -euo pipefail

SRC="$(cd "$(dirname "$0")" && pwd)"
DATA="$HOME/Library/Application Support/ytplamo"
APP="$HOME/Applications/ytplamo.app"

[[ "$(uname -s)" == "Darwin" && "$(uname -m)" == "arm64" ]] || { echo "Apple Silicon の Mac 専用です"; exit 1; }
export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin"

missing=()
command -v python3.12 >/dev/null || missing+=(python@3.12)
command -v ffmpeg >/dev/null || missing+=(ffmpeg)
command -v deno >/dev/null || missing+=(deno)
if (( ${#missing[@]} )); then
  echo "先に次を実行してください:  brew install ${missing[*]}"
  exit 1
fi

echo "== Python 環境を準備（初回は数分かかります）"
mkdir -p "$DATA/app/web"
python3.12 -m venv "$DATA/venv"
"$DATA/venv/bin/pip" install -q -U pip
"$DATA/venv/bin/pip" install -U -r "$SRC/requirements.txt"

echo "== アプリを作成"
cp "$SRC"/app.py "$SRC"/engine.py "$SRC"/server.py "$DATA/app/"
cp "$SRC"/web/* "$DATA/app/web/"
mkdir -p "$APP/Contents/MacOS" "$HOME/Library/Logs"
cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>ytplamo</string>
  <key>CFBundleIdentifier</key><string>local.ytplamo</string>
  <key>CFBundleExecutable</key><string>ytplamo</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>0.4.0</string>
  <key>LSArchitecturePriority</key><array><string>arm64</string></array>
  <key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
cat > "$APP/Contents/MacOS/ytplamo" <<'LAUNCH'
#!/bin/bash
DATA="$HOME/Library/Application Support/ytplamo"
exec "$DATA/venv/bin/python" "$DATA/app/app.py" >> "$HOME/Library/Logs/ytplamo.log" 2>&1
LAUNCH
chmod +x "$APP/Contents/MacOS/ytplamo"

echo "完了しました: $APP"
echo "起動:  open \"$APP\""
