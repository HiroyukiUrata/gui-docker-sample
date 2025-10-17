# GUI + Docker バックエンド サンプル

このアプリケーションは、PythonのデスクトップGUI (CustomTkinter) から、バックエンドで動作するDockerコンテナを制御するサンプルです。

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

### アプリケーションの実行 (開発時)

開発中は、GUIとバックエンドを連携させて動作確認を行います。

1.  **Docker Desktopが起動していることを確認します。**
2.  ターミナルで以下のコマンドを実行してGUIアプリケーションを起動します。
    ```bash
    python gui_app.py
    ```
3.  GUIが起動すると、自動的にバックエンドのDockerコンテナがビルドされ、起動します。

### バックエンドの操作とデバッグ

開発中にバックエンドの動作を個別に確認したい場合や、詳細なログを確認したい場合は、以下のコマンドが役立ちます。

#### バックエンドのみを起動/停止する

-   **起動**: バックエンドのAPIサーバーとVNCサーバーを起動します。
    ```bash
    docker-compose up --build
    ```
-   **停止**: 起動しているコンテナを停止・削除します。
    ```bash
    docker-compose down
    ```

#### バックエンドのログを確認する

バックエンド（Dockerコンテナ）が出力するログを確認するには、2つの方法があります。

1.  **リアルタイムでログを確認する (推奨)**:
    ターミナルで以下のコマンドを実行すると、コンテナのログがリアルタイムで表示されます。APIのリクエストやPlaywrightの動作状況を確認するのに便利です。
    ```bash
    docker logs -f gui-docker-sample-app
    ```
    (`-f` は "follow" の略で、ログを追跡し続けます。停止するには `Ctrl+C` を押します。)

2.  **ログファイルを確認する**:
    コンテナ内のログは、ホストマシンの `./logs` フォルダにも保存されます。過去のログを確認したい場合に利用できます。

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