"""Небольшой клиент Telegram Bot API на стандартной библиотеке."""

import json
from urllib.request import Request, urlopen

from .bot import MENU_BUTTON_TEXT

API_URL = "https://api.telegram.org/bot{token}/{method}"


class TelegramApiError(Exception):
    pass


def call(token: str, method: str, **params) -> dict:
    request = Request(
        API_URL.format(token=token, method=method),
        data=json.dumps(params).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=15) as response:
        data = json.load(response)
    if not data.get("ok"):
        raise TelegramApiError(data.get("description", "Ошибка Telegram"))
    return data["result"]


def setup_bot(token: str, public_url: str, webhook_secret: str) -> None:
    """Направляет сообщения бота на сайт и ставит кнопку меню с мини-аппом."""
    base_url = public_url.rstrip("/")
    call(
        token,
        "setWebhook",
        url=f"{base_url}/telegram/webhook",
        secret_token=webhook_secret,
        allowed_updates=["message"],
        drop_pending_updates=True,
    )
    call(
        token,
        "setChatMenuButton",
        menu_button={
            "type": "web_app",
            "text": MENU_BUTTON_TEXT,
            "web_app": {"url": f"{base_url}/"},
        },
    )
