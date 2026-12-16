<div align="center">

<img src="docs/icon.png" width="128" alt="KoeMojiのアイコン">

# KoeMoji

### KoeMoji Translate

**YouTubeを観ながら、そのまま日本語字幕。**<br>
PLaMo 3 Translate と Whisper を Mac の中で動かす翻訳プレーヤー

![macOS](https://img.shields.io/badge/macOS-Apple_Silicon-000000?style=flat-square&logo=apple&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=flat-square&logo=python&logoColor=white)
![MLX](https://img.shields.io/badge/MLX-on--device-8A2BE2?style=flat-square)
![Model](https://img.shields.io/badge/PLaMo_3-Translate-1f5fbf?style=flat-square)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/dark.png">
  <img src="docs/light.png" width="880" alt="KoeMojiのメイン画面。左に動画と翻訳字幕、右に字幕一覧">
</picture>

<sub>画面はサンプルです（映像と字幕の文章は撮影用に差し替えています）</sub>

</div>

---

## ✨ できること

| | 機能 | 内容 |
|:-:|---|---|
| 💬 | **字幕翻訳** | 動画の字幕を、再生位置の近くから順に翻訳 |
| 🎙️ | **音声翻訳** | Whisperで文字起こしして翻訳。字幕の無い動画もOK |
| 🖱️ | **自由な字幕配置** | ドラッグで好きな場所へ。別ウィンドウにも分離 |
| 📜 | **字幕一覧** | クリックでその位置へジャンプ |
| 💾 | **書き出し** | SRT保存・コピー |
| 🌗 | **テーマ** | ライト / ダーク / システム連動 |
| 🎨 | **アイコン** | 「設定」から6色を選択（初期値はグラファイト） |

翻訳と文字起こしは Mac の中で実行します。動画と字幕の取得、初回のモデルダウンロードにはネット接続が必要です。

## 🪟 字幕ウィンドウ

字幕だけを切り離して、画面の好きな場所に常に手前で表示できます。

<div align="center">
  <img src="docs/subtitle-window.png" width="720" alt="翻訳と原文を表示した字幕ウィンドウ">
</div>

## 🚀 はじめかた

[Homebrew](https://brew.sh) が必要です。

```bash
brew install python@3.12 ffmpeg deno

git clone https://github.com/kum4423/koemoji.git
cd koemoji
bash install.sh

open ~/Applications/KoeMoji.app
```

初回の再生時に翻訳モデル（音声翻訳では Whisper も）をダウンロードします。

**更新**

```bash
git pull
bash install.sh
```

> [!NOTE]
> 旧名称（ytplamo）からの更新: `install.sh` が設定とデータを `KoeMoji` に引き継ぎ、旧アプリ `ytplamo.app` を削除します。
> 既存のクローンは、ディレクトリ名はそのままで `git remote set-url origin https://github.com/kum4423/koemoji.git` を実行すると、新しいURLを向きます（旧URLも自動で転送されます）。

## 🎮 使い方

1. YouTubeのURLを貼り付けて <kbd>Enter</kbd>
2. 上のスイッチで **字幕翻訳 / 音声翻訳** を選ぶ
3. 「設定」で元の言語・翻訳先・モデルを選ぶ

| 操作 | 動き |
|---|---|
| 字幕をドラッグ | 移動 |
| 字幕をダブルクリック | 元の位置へ戻す |
| 字幕一覧をクリック | その位置から再生 |
| <kbd>Esc</kbd> | 大きい表示を終了（動画をクリックした直後は画面のボタンを使用） |

## 🧠 モデル

| サイズ | 特徴 |
|---|---|
| `0.8B` | 最速 |
| `2B` | 推奨（初期設定） |
| `8B` | 高品質 |

## 🛠️ 困ったときは

<details>
<summary><b>ログを見る・直接起動する</b></summary>

ログは `~/Library/Logs/KoeMoji.log` にあります。ターミナルから直接起動すると、エラーがその場で見えます。

```bash
cd "$HOME/Library/Application Support/KoeMoji"
venv/bin/python app/app.py
```
</details>

<details>
<summary><b>モデル無しで画面だけ確認する</b></summary>

```bash
python3 server.py --mock   # http://127.0.0.1:8765/ を開く
```
</details>

<details>
<summary><b>制限事項</b></summary>

- 投稿者が埋め込みを禁止している動画は再生できません
- ライブ配信は未対応です
- 音声翻訳は20秒ごとに文字起こしするため、境目で文が切れることがあります
- 字幕の別ウィンドウを使うときは、本体を最小化しないでください
- 別ウィンドウは、他のアプリのフルスクリーン上には表示されません
- Dockの表示名がPythonになることがあります
- アイコンを変えた直後は、Finderの表示に反映されるまで時間がかかることがあります
</details>

<details>
<summary><b>アンインストール</b></summary>

`~/Applications/KoeMoji.app` と `~/Library/Application Support/KoeMoji` を削除します。
モデルは `~/.cache/huggingface/hub` にあります。
</details>

## 📄 ライセンス

翻訳モデルは **PLaMo Community License** です。商用利用する場合は条件を確認してください。
モデルは、付属のコードを実行する設定（`trust_remote_code`）で読み込みます。
