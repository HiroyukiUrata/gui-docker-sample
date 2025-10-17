# R-Engagement Controller

このアプリケーションは、Rakuten Roomにおけるユーザーとのエンゲージメント活動を自動化・支援するためのデスクトップGUIツールです。

## 必要なもの

このアプリケーションを利用するには、お使いのPCに **Docker Desktop** がインストールされている必要があります。

- [Docker Desktop 公式サイト](https://www.docker.com/products/docker-desktop/)

## 使い方 (ユーザー向け)

1.  **Docker Desktopを起動します。**
2.  配布されたフォルダの中にある `R-Engagement-Controller.exe` をダブルクリックしてアプリケーションを起動します。
3.  GUIが立ち上がると、バックグラウンドで自動的にタスク実行用の環境（Dockerコンテナ）が起動します。
4.  GUIのボタンが有効になったら、タスクを選択して実行できます。

## 開発者向け情報

### 開発環境のセットアップ

1.  リポジトリをクローンします。
2.  Python 3.9以上をインストールします。
3.  必要なPythonライブラリをインストールします。
    ```bash
    # バックエンド用ライブラリ
    pip install -r requirements.txt

    # GUIアプリ用ライブラリ
    pip install -r requirements-gui.txt

    # exe化用ライブラリ
    pip install pyinstaller
    ```

### GUIアプリの実行 (開発時)

開発中にGUIアプリを直接実行する場合は、以下のコマンドを使用します。

```bash
python gui_app.py
```

### exe化の手順 (配布用ファイルの作成)

`PyInstaller` を使用して、GUIアプリケーションを単一の実行可能ファイル (`.exe`) にパッケージングします。これにより、Pythonがインストールされていない環境でもアプリケーションを実行できるようになります。

1.  ターミナルでプロジェクトのルートディレクトリに移動します。
2.  以下のコマンドを実行して、`.exe` ファイルをビルドします。

    ```bash
    pyinstaller --onefile --windowed --name R-Engagement-Controller gui_app.py
    ```
    - `--onefile`: 関連するライブラリをすべて1つの `.exe` ファイルにまとめます。
    - `--windowed`: 実行時に背後でコンソールウィンドウが表示されないようにします。
    - `--name`: 生成される `.exe` ファイルの名前を指定します。

3.  ビルドが完了すると、プロジェクト内に `dist` フォルダが作成され、その中に `R-Engagement-Controller.exe` が生成されます。

4.  以下のファイルとフォルダをまとめて、ユーザーに配布します。

    ```
    /（配布用フォルダ）
    ├── R-Engagement-Controller.exe  <-- GUIアプリ本体
    ├── app/                         <-- バックエンドのコード
    ├── db/                          <-- データベースや設定ファイル
    ├── logs/                        <-- ログファイル
    ├── Dockerfile
    └── docker-compose.yml
    ```