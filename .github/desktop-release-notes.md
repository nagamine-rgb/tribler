本家 [Tribler](https://github.com/Tribler/tribler) を改造した非公式版です。

## このリリースでの追加
- **スマホから操作**：「設定 → スマホから操作」でオンにすると、スマホのブラウザからダウンロードの確認・停止・再開・削除ができます。Tailscale（無料）を使うので、自分の機器からしか接続できず、インターネットには公開されません。表示されるQRコードをスマホで読み取るだけで開けます
- スマホの画面幅では、ダウンロード一覧が大きなボタン付きのカード表示になります

### 使い方
1. このパソコンとスマホに [Tailscale](https://tailscale.com/download) を入れて、同じアカウントでログイン
2. Triblerの「設定 → スマホから操作」でオンにする
3. 表示されたQRコードをスマホのカメラで読み取る（スマホのTailscaleをオンにしておく）

## 本家との違い
- 日本語に対応（Windowsが日本語なら自動で日本語）
- 「フォルダを開く」でエクスプローラーがTriblerの手前に開きます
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
