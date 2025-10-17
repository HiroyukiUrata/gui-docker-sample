# ベースイメージ
FROM mcr.microsoft.com/playwright/python:v1.55.0-jammy

# --- VNCと日本語環境のセットアップ ---
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y \
    tigervnc-standalone-server \
    x11-xserver-utils \
    x11vnc \
    supervisor \
    fonts-noto-cjk \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# VNCサーバーの設定
ENV VNC_PORT=5900
ENV DISPLAY=:0
RUN mkdir -p /root/.vnc && echo "password" | vncpasswd -f > /root/.vnc/passwd && chmod 600 /root/.vnc/passwd

# 作業ディレクトリ
WORKDIR /app

# 必要なライブラリをインストール
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# uvicornの--reloadオプションが依存するライブラリをインストール
RUN pip install watchfiles

# アプリケーションコードをコピー
COPY ./app /app

# Supervisorの設定ファイルをコピー
COPY ./app/supervisord.conf /etc/supervisor/conf.d/supervisord.conf

# Supervisorを起動
CMD ["/usr/bin/supervisord", "-c", "/etc/supervisor/conf.d/supervisord.conf"]
