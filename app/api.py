from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, FileResponse
from fastapi.templating import Jinja2Templates
import schedule
import re
import logging
import os
import json
from pydantic import BaseModel
from pathlib import Path

# タスク定義を一元的にインポート
from app.core.task_definitions import TASK_DEFINITIONS
from app.core.database import get_error_products_in_last_24h
from app.core.logging_config import LOG_FILE # ログファイルのパスをインポート
from app.core.config_manager import get_config, save_config, SCREENSHOT_DIR
from app.core.scheduler_utils import run_threaded, run_task_with_random_delay
from datetime import date, timedelta


SCHEDULE_FILE = "db/schedules.json"
SCHEDULE_PROFILES_DIR = "db/schedule_profiles"

class TimeEntry(BaseModel):
    time: str
    count: int

# --- Pydantic Models ---
class ScheduleUpdateRequest(BaseModel):
    tag: str
    enabled: bool
    times: list[TimeEntry]

class ProfileNameRequest(BaseModel):
    profile_name: str

class ConfigUpdateRequest(BaseModel):
    # すべてのフィールドをオプショナル（任意）に変更
    max_delay_minutes: int | None = None
    playwright_headless: bool | None = None
    procurement_method: str | None = None


# --- HTML Routes ---
router = APIRouter()

@router.get("/", response_class=HTMLResponse)
async def read_root(request: Request):
    """
    トップページを表示し、現在のスケジュール一覧を渡す
    """
    return request.app.state.templates.TemplateResponse("index.html", {"request": request})

@router.get("/logs", response_class=HTMLResponse)
async def read_logs(request: Request):
    """ログ確認ページを表示する"""
    return request.app.state.templates.TemplateResponse("logs.html", {"request": request})

@router.get("/chat", response_class=HTMLResponse)
async def read_chat(request: Request):
    """AIチャットページを表示する"""
    return request.app.state.templates.TemplateResponse("chat.html", {"request": request})

@router.get("/system-config", response_class=HTMLResponse)
async def read_system_config(request: Request):
    """システムコンフィグページを表示する"""
    return request.app.state.templates.TemplateResponse("config.html", {"request": request})

@router.get("/error-management", response_class=HTMLResponse)
async def read_error_management(request: Request):
    """エラー管理ページを表示する"""
    # ファイル名を解析するための正規表現パターン
    # 例: error_いいね_20231027-103045.png
    filename_pattern = re.compile(r'^(?P<prefix>[^_]+)_(?P<action_name>.+)_(?P<timestamp>\d{8}-\d{6})\.png$')
    
    files = []
    file_details = {}
    
    screenshot_path = Path(SCREENSHOT_DIR)
    if screenshot_path.exists():
        try:
            # ファイルを更新日時の降順（新しいものが上）でソート
            sorted_paths = sorted(
                screenshot_path.iterdir(),
                key=lambda f: f.stat().st_mtime,
                reverse=True
            )
        except FileNotFoundError:
            sorted_paths = []

        for f_path in sorted_paths:
            if f_path.is_file() and f_path.suffix.lower() == '.png':
                filename = f_path.name
                files.append(filename)
                
                action_name = "不明なアクション"
                error_timestamp_display = "不明な日時"

                match = filename_pattern.match(filename)
                if match:
                    parsed_data = match.groupdict()
                    action_name = parsed_data['action_name'].replace('_', ' ') # アンダースコアをスペースに
                    raw_timestamp = parsed_data['timestamp']
                    try:
                        from datetime import datetime
                        dt_obj = datetime.strptime(raw_timestamp, '%Y%m%d-%H%M%S')
                        error_timestamp_display = dt_obj.strftime('%Y-%m-%d %H:%M:%S')
                    except ValueError:
                        error_timestamp_display = f"不正な日時 ({raw_timestamp})"
                
                file_details[filename] = {'action_name': action_name, 'error_timestamp': error_timestamp_display}

    # 既存のエラー商品表示機能はそのままに、スクリーンショットの情報を追加で渡す
    return request.app.state.templates.TemplateResponse("error_management.html", {"request": request, "files": files, "file_details": file_details})

# --- API Routes ---
@router.get("/api/schedules")
async def get_schedules():
    """現在のスケジュール情報をJSONで返す"""
    # 1. タスク定義を元にレスポンスの雛形を作成
    all_tasks = {}
    for tag, definition in TASK_DEFINITIONS.items():
        # スケジュールに表示する条件:
        # 1. is_debugがFalseである (通常のタスク)
        # 2. または、is_debugがTrueでも、show_in_scheduleが明示的にTrueである (デバッグタスクだがスケジュールも許可)
        is_schedulable = not definition.get("is_debug", False) or definition.get("show_in_schedule", False)
        if is_schedulable and definition.get("show_in_schedule", True):

            all_tasks[tag] = {"tag": tag, "name_ja": definition["name_ja"], "enabled": True, "times": [], "next_run": None}

    # 2. ファイルから保存されたスケジュール情報（enabledフラグ含む）を読み込んでマージ
    saved_schedules = _load_schedules_from_file()
    for tag, data in saved_schedules.items():
        if tag in all_tasks:
            if isinstance(data, dict): # 新フォーマット
                all_tasks[tag]["enabled"] = data.get("enabled", True)
                all_tasks[tag]["times"] = data.get("times", [])
            elif isinstance(data, list): # 旧フォーマット
                all_tasks[tag]["times"] = data

    # 3. 現在アクティブなジョブの情報を雛形にマージする
    for job in schedule.get_jobs():
        if not job.tags:
            continue
        tag = list(job.tags)[0]
        if tag in all_tasks:
            # 最も近い次の実行時刻を更新
            current_next_run = all_tasks[tag].get("next_run")
            # 日付オブジェクトで比較するために、文字列から変換
            if isinstance(current_next_run, str):
                from datetime import datetime
                current_next_run = datetime.strptime(current_next_run, "%Y-%m-%d %H:%M:%S")

            if not current_next_run or job.next_run < current_next_run:
                 all_tasks[tag]["next_run"] = job.next_run

    # next_runを文字列に変換し、時刻をソート
    for task in all_tasks.values():
        if task["next_run"] and not isinstance(task["next_run"], str):
            next_run_datetime = task["next_run"]
            today = date.today()
            
            day_prefix = ""
            if next_run_datetime.date() == today:
                day_prefix = "今日"
            elif next_run_datetime.date() == today + timedelta(days=1):
                day_prefix = "明日"
            else:
                day_prefix = next_run_datetime.strftime('%m/%d')
            task["next_run"] = f"({day_prefix}) {next_run_datetime.strftime('%H:%M')}"
        task["times"].sort(key=lambda x: x['time'])

    return JSONResponse(content=list(all_tasks.values()))

def _load_schedules_from_file():
    """スケジュールファイルを読み込む内部関数"""
    if not os.path.exists(SCHEDULE_FILE): return {}
    try:
        with open(SCHEDULE_FILE, "r") as f: return json.load(f)
    except (IOError, json.JSONDecodeError): return {}

@router.get("/api/schedule-profiles")
async def get_schedule_profiles():
    """保存されているスケジュールプロファイルの一覧を返す"""
    os.makedirs(SCHEDULE_PROFILES_DIR, exist_ok=True)
    profiles = []
    for filename in os.listdir(SCHEDULE_PROFILES_DIR):
        if filename.endswith(".json"):
            profiles.append(os.path.splitext(filename)[0])
    return JSONResponse(content=sorted(profiles))

@router.post("/api/schedule-profiles")
async def save_schedule_profile(request: ProfileNameRequest):
    """現在のスケジュールを新しいプロファイルとして保存する"""
    profile_name = request.profile_name
    if not re.match(r'^[a-zA-Z0-9_.\-ぁ-んァ-ヶー一-龠々 ]+$', profile_name):
        return JSONResponse(
            status_code=400,
            content={"status": "error", "message": "プロファイル名に使用できない文字が含まれています。"}
        )
    
    profile_path = os.path.join(SCHEDULE_PROFILES_DIR, f"{profile_name}.json")
    
    try:
        current_schedules = _load_schedules_from_file()
        # `_save_schedules_to_file` は scheduler.py に移動したため、直接書き込む
        with open(profile_path, "w") as f:
            json.dump(current_schedules, f, indent=4, sort_keys=True)

        return JSONResponse(content={"status": "success", "message": f"プロファイル「{profile_name}」を保存しました。"})
    except Exception as e:
        logging.error(f"プロファイル '{profile_name}' の保存中にエラー: {e}")
        return JSONResponse(status_code=500, content={"status": "error", "message": "プロファイルの保存に失敗しました。"})

@router.put("/api/schedule-profiles/{profile_name}")
async def load_schedule_profile(profile_name: str):
    """指定されたプロファイルを現在のスケジュールとして読み込む"""
    profile_path = os.path.join(SCHEDULE_PROFILES_DIR, f"{profile_name}.json")
    if not os.path.exists(profile_path):
        return JSONResponse(status_code=404, content={"status": "error", "message": "プロファイルが見つかりません。"})

    try:
        with open(profile_path, "r") as f:
            profile_data = json.load(f)
        
        # `_save_schedules_to_file` と `reload_schedules` は scheduler.py 側で処理
        from app.core.scheduler import save_and_reload_schedules
        save_and_reload_schedules(profile_data)
        
        return JSONResponse(content={"status": "success", "message": f"プロファイル「{profile_name}」を読み込みました。"})
    except Exception as e:
        logging.error(f"プロファイル '{profile_name}' の読み込み中にエラー: {e}")
        return JSONResponse(status_code=500, content={"status": "error", "message": "プロファイルの読み込みに失敗しました。"})

@router.delete("/api/schedule-profiles/{profile_name}")
async def delete_schedule_profile(profile_name: str):
    """指定されたプロファイルを削除する"""
    profile_path = os.path.join(SCHEDULE_PROFILES_DIR, f"{profile_name}.json")
    if not os.path.exists(profile_path):
        return JSONResponse(status_code=404, content={"status": "error", "message": "プロファイルが見つかりません。"})
    try:
        os.remove(profile_path)
        return JSONResponse(content={"status": "success", "message": f"プロファイル「{profile_name}」を削除しました。"})
    except Exception as e:
        logging.error(f"プロファイル '{profile_name}' の削除中にエラー: {e}")
        return JSONResponse(status_code=500, content={"status": "error", "message": "プロファイルの削除に失敗しました。"})

@router.get("/api/config-tasks")
async def get_config_tasks():
    """システムコンフィグ用のタスクリストをJSONで返す"""
    debug_tasks = []
    for tag, definition in TASK_DEFINITIONS.items():
        if definition.get("is_debug", True):
            debug_tasks.append({
                "tag": tag, 
                "name_ja": definition["name_ja"],
                "description": definition.get("description", ""),
                "order": definition.get("order", 999)
            })
    
    return JSONResponse(content=sorted(debug_tasks, key=lambda x: x["order"]))

@router.get("/api/config")
async def read_config():
    """現在の設定をJSONで返す"""
    return JSONResponse(content=get_config())

@router.get("/api/errors")
async def get_error_products():
    """エラー商品（過去24時間）のリストをJSONで返す"""
    products = get_error_products_in_last_24h()
    # get_error_products_in_last_24h は既に辞書のリストを返す
    return JSONResponse(content=products)

@router.get("/api/screenshots/{filename}")
async def get_screenshot_file(filename: str):
    """スクリーンショット画像ファイルを返す"""
    # ファイル名の安全性を確認（ディレクトリトラバーサル攻撃を防ぐ）
    if ".." in filename or "/" in filename or "\\" in filename:
        raise HTTPException(status_code=400, detail="不正なファイル名です。")
    
    file_path = Path(SCREENSHOT_DIR) / filename
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="ファイルが見つかりません。")
    return FileResponse(path=file_path, media_type="image/png")

@router.delete("/api/screenshots/{filename}")
async def delete_screenshot_file(filename: str):
    """指定されたスクリーンショットファイルを削除する"""
    # ファイル名の安全性を確認（ディレクトリトラバーサル攻撃を防ぐ）
    if ".." in filename or "/" in filename or "\\" in filename:
        raise HTTPException(status_code=400, detail="不正なファイル名です。")
    
    file_path = Path(SCREENSHOT_DIR) / filename
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="ファイルが見つかりません。")
    
    os.remove(file_path)
    logging.info(f"スクリーンショットを削除しました: {file_path}")
    return JSONResponse(content={"status": "success", "message": "ファイルを削除しました。"})

@router.post("/api/config")
async def update_config(config_request: ConfigUpdateRequest):
    """設定を更新する"""
    current_config = get_config()
    # リクエストで送信された値（Noneでないもの）だけを更新する
    update_data = config_request.dict(exclude_unset=True)
    current_config.update(update_data)
    save_config(current_config)
    return {"status": "success", "message": "設定を更新しました。"}


@router.post("/api/schedules/update")
async def update_schedule(update_request: ScheduleUpdateRequest):
    """指定されたタグのジョブの実行時刻をすべて更新する"""
    tag = update_request.tag
    definition = TASK_DEFINITIONS.get(tag)
    if not definition:
        return JSONResponse(status_code=404, content={"status": "error", "message": f"Task definition for '{tag}' not found."})

    # そのタグを持つ既存のジョブをすべてキャンセル
    schedule.clear(tag)

    # タスクが有効な場合のみ、新しい時刻リストに基づいてジョブを再作成
    if update_request.enabled:
        for entry in update_request.times:
            if re.match(r'^([01]\d|2[0-3]):([0-5]\d)$', entry.time):
                # タスク定義からのデフォルト引数を取得し、スケジュール固有の引数で上書き
                job_kwargs = definition.get("default_kwargs", {}).copy()
                job_kwargs['count'] = entry.count

                task_func = definition.get("function")
                if task_func:
                    # 通常のタスクの場合
                    job_kwargs['task_to_run'] = task_func
                    schedule.every().day.at(entry.time).do(run_threaded, run_task_with_random_delay, **job_kwargs).tag(tag)
                elif "flow" in definition:
                    # フロータスクの場合
                    schedule.every().day.at(entry.time).do(run_threaded, _run_task_internal, tag=tag, **job_kwargs).tag(tag)
                else:
                    logging.warning(f"タスク '{tag}' には実行可能な関数またはフローが定義されていません。")

    # --- スケジュールファイルの保存ロジックを修正 ---
    # 既存のスケジュールを読み込み、今回の更新対象タグのデータだけを差し替える
    all_schedules = _load_schedules_from_file()

    # 新しい形式で保存: {"enabled": bool, "times": [...]}
    all_schedules[tag] = {
        "enabled": update_request.enabled,
        "times": [t.dict() for t in update_request.times]
    }

    # `_save_schedules_to_file` は scheduler.py 側で処理
    from app.core.scheduler import save_and_reload_schedules
    save_and_reload_schedules(all_schedules)

    return {"status": "success", "message": f"Task '{tag}' schedule updated."}

@router.post("/api/tasks/{tag}/run")
async def run_task_now(tag: str, request: Request):
    """
    指定されたタスクを即時実行する。
    フローの起点となるタスクとして実行される。
    """
    # リクエストボディがあればJSONとして解析し、なければ空の辞書を使用
    body = await request.json() if request.headers.get('content-type') == 'application/json' and await request.body() else {}
    logging.info(f"APIリクエスト受信: /api/tasks/{tag}/run, 引数: {body}")
    return _run_task_internal(tag, **body)

@router.get("/api/logs", response_class=PlainTextResponse)
async def get_logs():
    """ログファイルの内容をテキスト形式で返します。"""
    try:
        if not os.path.exists(LOG_FILE):
            return "ログファイルはまだ作成されていません。"
        
        with open(LOG_FILE, "r", encoding="utf-8") as f:
            # ファイルの末尾から最大1000行を読み込む
            lines = f.readlines()
            return "".join(lines[-1000:])
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"ログの読み込みに失敗しました: {str(e)}")


def _run_task_internal(tag: str, **kwargs):
    """
    タスクまたはフローを実行する内部関数。
    :param tag: 実行するタスクのタグ
    :param kwargs: タスクに渡される追加の引数（例: count）
    """
    # スケジュールライブラリが内部的に渡す可能性のある引数を除外
    flow_run_kwargs = {k: v for k, v in kwargs.items() if k != 'job_func'}

    logging.info(f"[_run_task_internal] 実行開始: tag={tag}, kwargs={flow_run_kwargs}")

    definition = TASK_DEFINITIONS.get(tag)
    if not definition:
        return JSONResponse(status_code=404, content={"status": "error", "message": f"Task '{tag}' not found."})

    # "flow" キーがあれば、フローとして実行
    flow_definition = definition.get("flow")
    if flow_definition:
        # 1. デフォルト引数をコピー
        flow_kwargs = definition.get("default_kwargs", {}).copy()
        # 2. スケジュール実行などから渡された引数で上書き
        flow_kwargs.update(flow_run_kwargs)
        # 3. GUIなどから直接渡された引数でさらに上書き
        flow_kwargs.update({k: v for k, v in kwargs.items() if v is not None and k != 'task_to_run'})

        logging.info(f"--- フロー実行開始: 「{definition['name_ja']}」, 引数: {flow_kwargs} ---")

        def run_flow():
            # flow_definitionが文字列かリストか判定
            last_task_result = None # 直前のタスクの結果を保持する変数
            if isinstance(flow_definition, str):
                tasks_in_flow = [(task.strip(), {}) for task in flow_definition.split('|')]
            else: # リスト形式の場合
                tasks_in_flow = flow_definition

            for i, (sub_task_id, sub_task_args) in enumerate(tasks_in_flow):
                if sub_task_id in TASK_DEFINITIONS:
                    sub_task_def = TASK_DEFINITIONS[sub_task_id]
                    logging.info(f"  フロー内のタスク実行 ({i+1}/{len(tasks_in_flow)}): 「{sub_task_def['name_ja']}」")
                    sub_task_func = sub_task_def["function"]
                    
                    # 引数を解決
                    final_kwargs = sub_task_def.get("default_kwargs", {}).copy()
                    # 1. フロー引数をキーワードで置換
                    for key, value in sub_task_args.items():
                        if value == "flow_count":
                            final_kwargs[key] = flow_kwargs.get('count')
                        elif value == "flow_target_account":
                            final_kwargs[key] = flow_kwargs.get('target_account')
                        # TODO: 他のフロー引数が必要な場合はここに追加
                        else:
                            final_kwargs[key] = value # 通常の引数を設定

                    # 2. 直前のタスクの結果をキーワード引数として渡す
                    #    generate-thank-you-messageタスクは users_data を必要とする
                    if sub_task_id == "generate-thank-you-message" and last_task_result is not None:
                        final_kwargs['users_data'] = last_task_result
                        logging.info(f"    -> 直前のタスク結果 ({len(last_task_result)}件のユーザーデータ) を引数 'users_data' に設定しました。")
                    
                    try:
                        task_result = sub_task_func(**final_kwargs)
                        last_task_result = task_result # 実行結果を保存
                        if task_result is False: # 明示的にFalseの場合のみ失敗とみなす
                            logging.error(f"フロー内のタスク「{sub_task_def['name_ja']}」が失敗しました。フローを中断します。")
                            break
                    except Exception as e:
                        logging.error(f"フロー内のタスク「{sub_task_def['name_ja']}」実行中に予期せぬエラーが発生しました: {e}", exc_info=True)
                        logging.error("フローの実行を中断します。")
                        break
                else:
                    logging.error(f"フロー内のタスク「{sub_task_id}」が見つかりません。フローを中断します。")
                    break
            else: # ループが正常に完了した場合
                logging.info(f"--- フロー実行完了: 「{definition['name_ja']}」が正常に完了しました。 ---")
        
        run_threaded(run_flow)
        return {"status": "success", "message": f"タスクフロー「{definition['name_ja']}」(件数: {flow_kwargs.get('count')})の実行を開始しました。"}

    # フローではない単一タスクの実行
    task_func = definition.get("function")
    if not task_func:
        return JSONResponse(status_code=400, content={"status": "error", "message": f"Task '{tag}' is a flow but was called as a single task, or has no function."})

    # 結果を待って返すタイプのタスク
    if tag in ["check-login-status", "save-auth-state", "test-check-login-status", "test-save-auth-state"]:
        # save-auth-stateは手動操作のため、タイムアウトを長めに設定(5分+α)
        timeout = 310 if "save-auth-state" in tag else 60

        # task_wrapperは後続タスクを呼び出す可能性があるため、直接タスク関数を呼び出す
        job_thread, result_container = run_threaded(task_func, **kwargs)
        job_thread.join(timeout=timeout) # タスクに応じた時間待つ
        if job_thread.is_alive():
            return JSONResponse(status_code=500, content={"status": "error", "message": "タスクがタイムアウトしました。"})
        
        result = result_container.get('result')
        logging.info(f"スレッドから受け取った結果 (タスク: {tag}): {result} (型: {type(result)})")
        if "check-login-status" in tag or "test-check-login-status" in tag:
            message = "成功: ログイン状態が維持されています。" if result else "失敗: ログイン状態が確認できませんでした。"
        elif "save-auth-state" in tag:
            message = "成功: 認証状態を保存しました。" if result else "失敗: 認証状態の保存に失敗しました。詳細はログを確認してください。"
        else:
            message = "タスクが完了しました。" # フォールバックメッセージ
        
        logging.info(f"APIレスポンス (タスク: {tag}): {message}")

        return JSONResponse(content={"status": "success" if result else "error", "message": message})

    # 上記以外のバックグラウンドで実行するタスク
    # 1. デフォルト引数を取得, 2. 実行時引数で上書き
    final_kwargs = definition.get("default_kwargs", {}).copy() 
    final_kwargs.update(kwargs)
    run_threaded(task_func, **final_kwargs) 

    message = f"タスク「{definition['name_ja']}」の実行を開始しました。"
    logging.info(f"APIレスポンス (タスク: {tag}): {message}")
    return {"status": "success", "message": message}