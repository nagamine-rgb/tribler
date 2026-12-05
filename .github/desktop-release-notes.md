本家 [Tribler](https://github.com/Tribler/tribler) を改造した非公式版です。

## このリリースでの修正
- 「フォルダを開く」で、エクスプローラーがTriblerの後ろではなく手前に開くようにしました
- 日本語に対応しました。Windowsが日本語なら自動で日本語になります（右上の言語ボタンで変更可能）
- 保存先にスペースが入っていると「フォルダを開く」で別の場所が開く問題を修正しました

## 本家との違い
- ブラウザのタブではなく、専用ウィンドウ（WebView2）で開きます。ウィンドウを閉じてもトレイで動き続け、トレイの「Open」でまた開けます
- ダウンロード一覧の反応を速くしました。操作の直後や状態が変わったときにすぐ更新します
- タブを切り替えた瞬間に正しい一覧を表示します。古い一覧が残ったり、古い一覧で上書きされたりしなくなりました
- 「フォルダを開く」でダウンロード先のフォルダを開けます（右クリックメニュー、ツールバー、行のダブルクリック）

## ダウンロード
- `Tribler_*-desktop_x64.exe`：インストーラー
- `Tribler-*-portable.zip`：インストール不要版（展開して `tribler.exe` を起動）

## 注意
- 署名のないexeです。初回はWindowsの「PCを保護しました」画面が出るので、「詳細情報」→「実行」で起動してください
- 公式版のTriblerは先に終了してください。設定とダウンロード一覧（`%APPDATA%\.Tribler`）は公式版と共有します
- 本家と同じく GPLv3 です。ソースは `desktop-window` ブランチにあります

---

Unofficial build of Tribler with a native window instead of a browser tab, a more responsive download list, and an "Open folder" action. Source: `desktop-window` branch. GPLv3.
