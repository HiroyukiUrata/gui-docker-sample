import customtkinter as ctk
import requests
import threading
import time
import logging
import os
from python_on_whales import DockerClient
from typing import Optional

# ロギング設定
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# APIサーバーのURL
API_BASE_URL = "http://localhost:8001/api"

# このスクリプトが存在するディレクトリをプロジェクトのルートとして定義
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))

def get_docker_client():
    """Dockerクライアントを取得する"""
    logging.info("Dockerクライアントの取得を試みます...")
    try:
        # DockerClientのインスタンス化を試みる。
        # これによりDockerがインストールされ、デーモンが起動しているかを確認する。
        docker = DockerClient(compose_files=[os.path.join(PROJECT_DIR, "docker-compose.yml")])
        if not docker.compose.is_installed():
            logging.error("Docker Compose V2が見つかりません。")
            print("エラー: Docker Compose V2が見つかりません。Docker Desktopの設定で 'Use Docker Compose V2' が有効になっているか確認してください。")
            return None
        # Dockerデーモンとの接続をpingで確認
        docker.info()
        logging.info("Dockerクライアントの取得に成功しました。")
        return docker
    except Exception as e:
        logging.error(f"Dockerへの接続に失敗しました: {e}", exc_info=False)
        print("エラー: Dockerに接続できません。Docker Desktopがインストールされ、起動しているか確認してください。")
        return None

def start_container(docker: DockerClient, window):
    """docker-compose upをバックグラウンドで実行する"""
    logging.info("バックエンドコンテナの起動処理を開始します。")
    window.log_message("バックエンドコンテナを起動しています...")
    try:
        # イメージをビルドし、コンテナを起動する
        logging.info("イメージをビルドし、コンテナを起動します...")
        window.log_message("イメージをビルドし、コンテナを起動しています...")
        docker.compose.up(detach=True, build=True)
        
        # --- バックエンドの準備ができるまで接続を試行し続ける ---
        max_retries = 45  # 最大試行回数 (約45秒)
        retry_interval = 1  # 試行間隔 (秒)
        logging.info(f"バックエンドの準備を待ちます... (最大{max_retries}秒)")
        window.log_message("バックエンドの準備を待っています...")

        for i in range(max_retries):
            try:
                #logging.info(f"バックエンドへの接続を試行中... ({i+1}/{max_retries})")
                response = requests.get(f"{API_BASE_URL}/config", timeout=2)
                if response.status_code == 200:
                    logging.info("バックエンドへの接続に成功しました。")
                    window.log_message("バックエンドの準備ができました。")
                    window.on_backend_ready()
                    return # 成功したのでループを抜ける
            except requests.exceptions.RequestException:
                pass # 接続失敗時は何もせず、次のループへ
            time.sleep(retry_interval) # 成功・失敗にかかわらず、次の試行まで待機する

        raise TimeoutError(f"バックエンドの起動がタイムアウトしました ({max_retries}秒)。")
    except Exception as e:
        logging.error(f"コンテナの起動に失敗しました: {e}", exc_info=True)
        window.log_message(f"エラー: コンテナの起動に失敗しました。\n{e}")

def stop_container(docker: DockerClient):
    """docker-compose downを実行する"""
    logging.info("バックエンドコンテナを停止しています...")
    try:
        docker.compose.down()
        logging.info("コンテナを停止しました。")
    except Exception as e:
        logging.error(f"コンテナの停止中にエラーが発生しました: {e}")

def run_task(task_tag, **kwargs):
    """指定されたタスクを実行するAPIを呼び出す。引数はJSONボディとして送信する。"""
    payload = kwargs if kwargs else {}
    try:
        response = requests.post(f"{API_BASE_URL}/tasks/{task_tag}/run", json=payload)
        response.raise_for_status()
        return response.json().get("message", "リクエスト成功")
    except requests.exceptions.RequestException as e:
        return f"タスク '{task_tag}' の実行エラー: {e}"

class App(ctk.CTk):
    def __init__(self, docker_client: Optional[DockerClient]):
        super().__init__()

        self.docker_client = docker_client
        self.title("GUI Docker Sample")
        self.geometry("500x550")

        # --- ウィジェットの作成 ---
        self.label = ctk.CTkLabel(self, text="タスク一覧", font=ctk.CTkFont(size=16, weight="bold"))
        self.label.pack(pady=10)

        self.task_frame = ctk.CTkScrollableFrame(self, height=200)
        self.task_frame.pack(fill="x", padx=20)
        self.task_buttons = {}

        self.button_frame = ctk.CTkFrame(self)
        self.button_frame.pack(pady=10)

        self.run_button = ctk.CTkButton(self.button_frame, text="実行", state="disabled", command=self.run_selected_task)
        self.run_button.pack(side="left", padx=5)

        self.refresh_button = ctk.CTkButton(self.button_frame, text="タスクリスト更新", state="disabled", command=self.refresh_task_list)
        self.refresh_button.pack(side="left", padx=5)

        self.log_label = ctk.CTkLabel(self, text="ログ:")
        self.log_label.pack(pady=(10, 0))

        self.log_textbox = ctk.CTkTextbox(self, height=150, state="disabled")
        self.log_textbox.pack(fill="both", expand=True, padx=20, pady=(0, 20))

        self.selected_task_tag = None

        # アプリケーション終了時の処理を登録
        self.protocol("WM_DELETE_WINDOW", self.on_closing)

        if self.docker_client:
            # Dockerが利用可能な場合のみコンテナ起動を試みる
            threading.Thread(target=start_container, args=(self.docker_client, self), daemon=True).start()
        else:
            # Dockerが利用できない場合
            self.log_message("警告: Dockerに接続できませんでした。")
            self.log_message("タスクの実行はできません。")

    def on_closing(self):
        """ウィンドウが閉じられるときの処理"""
        if self.docker_client:
            stop_container(self.docker_client)
        self.destroy()

    def log_message(self, message):
        """ログボックスにメッセージを追加する"""
        self.log_textbox.configure(state="normal")
        self.log_textbox.insert("end", f"{message}\n")
        self.log_textbox.configure(state="disabled")
        self.log_textbox.see("end")

    def on_backend_ready(self):
        """バックエンドの準備ができたときの処理"""
        self.run_button.configure(state="normal")
        self.refresh_button.configure(state="normal")
        self.refresh_task_list()

    def refresh_task_list(self):
        """APIからタスクリストを取得してUIを更新する"""
        try:
            res = requests.get(f"{API_BASE_URL}/config-tasks")

            tasks = res.json()
            
            # 既存のボタンをクリア
            for widget in self.task_frame.winfo_children():
                widget.destroy()
            self.task_buttons.clear()

            sorted_tasks = sorted(tasks, key=lambda x: x.get('name_ja', ''))
            for task in sorted_tasks:
                tag = task['tag']
                name = task['name_ja']
                btn = ctk.CTkRadioButton(self.task_frame, text=name, variable=ctk.StringVar(), value=tag, command=lambda t=tag: self.select_task(t))
                btn.pack(anchor="w", padx=10, pady=2)
                self.task_buttons[tag] = btn
            
            self.log_message("タスクリストを更新しました。")
        except requests.exceptions.RequestException as e:
            self.log_message(f"エラー: タスクリストの取得に失敗しました。\n{e}")

    def select_task(self, tag):
        self.selected_task_tag = tag

    def run_selected_task(self):
        """選択されたタスクを実行する"""
        if not self.selected_task_tag:
            self.log_message("タスクが選択されていません。")
            return

        task_tag = self.selected_task_tag
        kwargs = {}

        if task_tag == 'user-engagement-flow':
            dialog = ctk.CTkInputDialog(text="ターゲットアカウントと件数を入力してください:", title="引数入力")
            # customtkinterには複数のInputを出す標準ダイアログがないため、簡易的に1つだけ入力
            # TODO: 複数の引数を入力できるカスタムダイアログを作成する
            target_account = dialog.get_input()
            if target_account:
                kwargs = {'target_account': target_account, 'count': 30} # countは固定値
            else:
                return # キャンセル

        logging.info(f"GUIからタスク実行をリクエスト: {task_tag}, 引数: {kwargs}")
        self.log_message(f"タスク '{task_tag}' を実行します...")
        # 実行は別スレッドで行い、UIが固まるのを防ぐ
        threading.Thread(target=lambda: self.log_message(run_task(task_tag, **kwargs)), daemon=True).start()

if __name__ == "__main__":
    ctk.set_appearance_mode("System")
    ctk.set_default_color_theme("blue")

    docker_client = get_docker_client()
    if docker_client:
        app = App(docker_client)
        app.mainloop()