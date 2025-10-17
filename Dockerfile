# ベースイメージ
FROM mcr.microsoft.com/playwright/python:v1.44.0-jammy

# --- VNCと日本語環境のセットアップ ---
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y \
    tigervnc-standalone-server \
    x11-xserver-utils \
    supervisor \
    fonts-noto-cjk \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# VNCサーバーの設定
ENV VNC_PORT=5900
ENV DISPLAY=:0
RUN mkdir -p ~/.vnc && echo "password" | vncpasswd -f > ~/.vnc/passwd && chmod 600 ~/.vnc/passwd

# 作業ディレクトリ
WORKDIR /app

# 必要なライブラリをインストール
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# アプリケーションコードをコピー
COPY ./app /app

# Supervisorの設定ファイルをコピー
COPY ./app/supervisord.conf /etc/supervisor/conf.d/supervisord.conf

# Supervisorを起動
CMD ["/usr/bin/supervisord", "-c", "/etc/supervisor/conf.d/supervisord.conf"]
