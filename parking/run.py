"""Локальный запуск для разработки: сервер Flask + https-туннель cloudflared.

Бот на время запуска переключается на адрес туннеля. После остановки верните
его на постоянный хостинг командой `flask --app parking.app setup-bot`.

Запуск из корня проекта:
    python -m parking.run
"""

import logging
import os
import re
import secrets
import subprocess
import sys
import time

from dotenv import load_dotenv

from .app import PROJECT_DIR
from .telegram_api import setup_bot

TUNNEL_URL_PATTERN = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
TUNNEL_TIMEOUT_SECONDS = 60

logger = logging.getLogger("parking")


def start_tunnel(cloudflared: str, port: int) -> tuple[subprocess.Popen, str]:
    command = [cloudflared, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"]
    process = subprocess.Popen(
        command, stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True, encoding="utf-8"
    )
    deadline = time.monotonic() + TUNNEL_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        line = process.stderr.readline()
        if not line:
            if process.poll() is not None:
                break
            continue
        match = TUNNEL_URL_PATTERN.search(line)
        if match:
            return process, match.group(0)
    process.terminate()
    raise RuntimeError("cloudflared не выдал адрес туннеля")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv(PROJECT_DIR / ".env")

    token = os.environ.get("BOT_TOKEN")
    if not token:
        sys.exit("Не задан BOT_TOKEN: впишите его в файл .env")
    port = int(os.environ.get("PORT", "5000"))
    cloudflared = os.environ.get("CLOUDFLARED_PATH", "cloudflared")

    tunnel, public_url = start_tunnel(cloudflared, port)
    secret = secrets.token_urlsafe(32)
    environment = {**os.environ, "PUBLIC_URL": public_url, "WEBHOOK_SECRET": secret}
    server = subprocess.Popen(
        [sys.executable, "-m", "flask", "--app", "parking.app", "run", "--port", str(port)],
        cwd=PROJECT_DIR,
        env=environment,
    )
    try:
        setup_bot(token, public_url, secret)
        logger.info("Мини-апп и бот работают через %s. Остановить — Ctrl+C", public_url)
        server.wait()
    except KeyboardInterrupt:
        logger.info("Остановка")
    finally:
        server.terminate()
        tunnel.terminate()


if __name__ == "__main__":
    main()
