# r_auto/app/tasks/engagement_api_client.py
import requests
import logging

# engagement_serviceのコンテナ名とポート番号
ENGAGEMENT_SERVICE_URL = "http://r_engagement:8001"

def call_engagement_service(task_name: str, **kwargs):
    """
    Engagement ServiceのAPIを呼び出してタスクを実行する
    """
    api_endpoint = f"{ENGAGEMENT_SERVICE_URL}/api/tasks/run"
    payload = {
        "task_name": task_name,
        "kwargs": kwargs
    }
    try:
        logging.info(f"Calling engagement service: {task_name} with {kwargs}")
        response = requests.post(api_endpoint, json=payload, timeout=10)
        response.raise_for_status() # エラーがあれば例外を発生させる
        logging.info(f"Successfully requested task '{task_name}' to engagement service.")
        return response.json()
    except requests.exceptions.RequestException as e:
        logging.error(f"Failed to call engagement service for task '{task_name}': {e}")
        raise
