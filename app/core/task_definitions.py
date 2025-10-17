from app.tasks.user_engagement_tasks import scrape_and_analyze_users_task, generate_thank_you_message_task
from app.tasks import (
    run_check_login_status,
    create_caption,
    run_save_auth_state,
    run_backup_database,
)

"""
システム内の全タスクの定義を一元管理する。
キー: プログラム内部で使われる一意の識別子（タグ）
値:
  name_ja: UIに表示される日本語名
  function: 実行されるタスク関数オブジェクト
  is_debug: デバッグ用タスクかどうかを示すフラグ
  description: UIに表示されるタスクの説明文
  order: UIでの表示順
"""

# --- タスク定義の基本構造 ---
# "タスクID": {
#     "name_ja": "UIに表示される日本語名",
#     "function": 実行される関数オブジェクト,
#     "is_debug": Trueにするとシステムコンフィグのデバッグ用タスク一覧に表示される,
#     "show_in_schedule": Falseにするとスケジュール設定画面に表示されなくなる（デフォルトはTrue）,
#     "description": "UIに表示されるタスクの説明文",
#     "order": UIでの表示順（小さいほど上）,
#     "default_kwargs": {"引数名": デフォルト値}, # タスク実行時のデフォルト引数
# }

# --- フロー定義の構造 ---
# "フローID": {
#     "name_ja": "フローの日本語名",
#     "function": None または プレースホルダー関数 (例: run_sample_flow_1),
#     "flow": [ ... ], # フローの内容を定義
#     ... (他のキーはタスク定義と同様)
# }

# --- `flow` キーの設定方法 ---
# 1. シンプルな文字列形式（引数なし）
#    "flow": "task-a | task-b | task-c"
#    -> task-a, task-b, task-c を順番に実行する。
#
# 2. 引数を指定できるリスト形式
#    "flow": [
#        ("task-a", {"arg1": "value1"}),  # task-a を arg1="value1" で実行
#        ("task-b", {}),                  # task-b を引数なしで実行
#        ("task-c", {"arg1": 123})        # task-c を arg1=123 で実行
#    ]
#
# --- フローからタスクへの引数引き渡し ---
# フロー定義の "default_kwargs" で設定した値を、フロー内の特定のタスクに引き渡すことができる。
#
# "default_kwargs": {"count": 25},
# "flow": [
#     ("some-task", {"count": "flow_count"})
# ]
# -> "flow_count" という特別なキーワードを指定すると、フローに渡された 'count' 引数（この場合は25）が
#    some-task の 'count' 引数として渡される。
# -> このキーワード "flow_count" は app/web/api.py で解釈される固定値。

TASK_DEFINITIONS = {
    "user-engagement-flow": {
        "name_ja": "ユーザーエンゲージメントフロー",
        "function": None,
        "is_debug": False,
        "default_kwargs": {"target_account": "default_user", "count": 30},
        "description": "指定アカウントのフォロワー等を分析し、お礼文を生成します。",
        "flow": [
            ("scrape-and-analyze-users", {"target_account": "flow_target_account", "count": "flow_count"}),
            ("generate-thank-you-message", {}) # 引数は前のタスクから自動で引き継がれる
        ],
        "order": 80,
    },

    # --- 以下、フローの構成要素となる個別タスク ---
    "scrape-and-analyze-users": {
        "name_ja": "ユーザー分析",
        "function": scrape_and_analyze_users_task,
        "is_debug": True,
        "default_kwargs": {"target_account": "default_user", "count": 30},
        "description": "指定アカウントのユーザー情報を取得します。",
        "order": 100,
    },
    "generate-thank-you-message": {
        "name_ja": "お礼文作成",
        "function": generate_thank_you_message_task,
        "is_debug": True,
        "description": "ユーザー情報リストを元にお礼文を生成します。",
        "order": 110,
    },

   "save-auth-state": {
        "name_ja": "認証状態の保存",
        "function": run_save_auth_state,
        "is_debug": True,
        "description": "VNC経由で手動ログインし、認証情報（Cookieなど）をファイルに保存してログイン状態を維持します。",
        "order": 40,
    },
    "check-login-status": {
        "name_ja": "ログイン状態チェック",
        "function": run_check_login_status,
        "is_debug": True,
        "description": "保存された認証情報を使って、現在ログイン状態が維持されているかを確認します。",
        "order": 30,
    },

}