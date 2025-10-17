import logging
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from .api import router as api_router
from .core.scheduler import initialize_scheduler

# ロギングの基本設定
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - [%(name)s:%(lineno)d] - %(message)s')

# FastAPIアプリケーションのインスタンスを作成
app = FastAPI()

# 静的ファイル（CSS, JS）のマウント
app.mount("/static", StaticFiles(directory="app/static"), name="static")

# テンプレートエンジンの設定
app.state.templates = Jinja2Templates(directory="app/templates")

# APIルーターの組み込み
app.include_router(api_router)

@app.on_event("startup")
def on_startup():
    """アプリケーション起動時にスケジューラーを初期化する"""
    initialize_scheduler()
