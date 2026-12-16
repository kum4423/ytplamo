#!/bin/bash
# KoeMoji を ~/Applications/KoeMoji.app としてインストールする。更新も同じコマンド。
set -euo pipefail

SRC="$(cd "$(dirname "$0")" && pwd)"
DATA="$HOME/Library/Application Support/KoeMoji"
APP="$HOME/Applications/KoeMoji.app"
LOG="$HOME/Library/Logs/KoeMoji.log"
# 旧名称（ytplamo）の置き場所。あれば引き継ぐ
OLD_DATA="$HOME/Library/Application Support/ytplamo"
OLD_APP="$HOME/Applications/ytplamo.app"
OLD_LOG="$HOME/Library/Logs/ytplamo.log"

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

if [[ -d "$OLD_DATA" && ! -e "$DATA" ]]; then
  echo "== 旧名称（ytplamo）の設定とデータを引き継ぎ"
  mv "$OLD_DATA" "$DATA"
fi
if [[ -f "$OLD_LOG" && ! -e "$LOG" ]]; then
  mv "$OLD_LOG" "$LOG"
fi

echo "== Python 環境を準備（初回は数分かかります）"
mkdir -p "$DATA/app/web/icons"
python3.12 -m venv "$DATA/venv"
# 引き継いだ venv では pip の起動スクリプトが旧パスを指すので、python -m pip で実行する
"$DATA/venv/bin/python" -m pip install -q -U pip
"$DATA/venv/bin/python" -m pip install -U -r "$SRC/requirements.txt"

echo "== アプリを作成"
cp "$SRC"/app.py "$SRC"/engine.py "$SRC"/server.py "$DATA/app/"
cp "$SRC"/web/*.{html,js,css} "$DATA/app/web/"
cp "$SRC"/web/icons/*.png "$DATA/app/web/icons/"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources" "$HOME/Library/Logs"
# 標準アイコン（A5）。設定で選んだアイコンは起動時に適用される
ICONSET="$(mktemp -d)/AppIcon.iconset"
mkdir -p "$ICONSET"
for n in 16 32 128 256; do
  sips -z $n $n "$SRC/web/icons/A5.png" --out "$ICONSET/icon_${n}x${n}.png" >/dev/null
  sips -z $((n * 2)) $((n * 2)) "$SRC/web/icons/A5.png" --out "$ICONSET/icon_${n}x${n}@2x.png" >/dev/null
done
cp "$SRC/web/icons/A5.png" "$ICONSET/icon_512x512.png"
iconutil -c icns "$ICONSET" -o "$APP/Contents/Resources/AppIcon.icns"
cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>KoeMoji</string>
  <key>CFBundleDisplayName</key><string>KoeMoji</string>
  <key>CFBundleIdentifier</key><string>local.koemoji</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>CFBundleExecutable</key><string>KoeMoji</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>0.6.0</string>
  <key>LSArchitecturePriority</key><array><string>arm64</string></array>
  <key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
cat > "$APP/Contents/MacOS/KoeMoji" <<'LAUNCH'
#!/bin/bash
DATA="$HOME/Library/Application Support/KoeMoji"
exec "$DATA/venv/bin/python" "$DATA/app/app.py" >> "$HOME/Library/Logs/KoeMoji.log" 2>&1
LAUNCH
chmod +x "$APP/Contents/MacOS/KoeMoji"

# 旧名称のアプリは、引き継ぎ後は動かないので片付ける
if [[ -d "$OLD_APP" ]]; then
  echo "== 旧アプリ（ytplamo.app）を削除"
  rm -rf "$OLD_APP"
fi

touch "$APP"
echo "完了しました: $APP"
echo "起動:  open \"$APP\""
