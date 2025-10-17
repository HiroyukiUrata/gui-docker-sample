import logging
from fastapi import FastAPI
from app.api import router as api_router
from app.core.logging_config import setup_logging


# ロギングの基本設定
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - [%(name)s:%(lineno)d] - %(message)s')
setup_logging()

# FastAPIアプリケーションのインスタンスを作成
app = FastAPI()

# APIルーターの組み込み
app.include_router(api_router)

@app.on_event("startup")
def on_startup():
    logging.info("FastAPI application startup complete.")
