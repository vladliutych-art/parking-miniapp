"""Локальный запуск: сервер Flask + https-туннель cloudflared + бот.

Запуск из корня проекта:
    python -m parking.run
"""

import asyncio
import logging
import os
import re
import subprocess
import sys
import time

from dotenv import load_dotenv

from .app import PROJECT_DIR
from .bot import run_bot

TUNNEL_URL_PATTERN = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
TUNNEL_TIMEOUT_SECONDS = 60

logger = logging.getLogger("parking")


def start_server(port: int) -> subprocess.Popen:
    command = [sys.executable, "-m", "flask", "--app", "parking.app", "run", "--port", str(port)]
    return subprocess.Popen(command, cwd=PROJECT_DIR)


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

    server = start_server(port)
    tunnel = None
    try:
        tunnel, webapp_url = start_tunnel(cloudflared, port)
        logger.info("Мини-апп доступен по адресу %s", webapp_url)
        asyncio.run(run_bot(token, webapp_url))
    except KeyboardInterrupt:
        logger.info("Остановка")
    finally:
        for process in (tunnel, server):
            if process is not None:
                process.terminate()


if __name__ == "__main__":
    main()
