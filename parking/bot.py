"""Ответы бота.

Бот работает через webhook: Telegram присылает каждое сообщение POST-запросом на сайт,
а сайт сразу в ответе возвращает, что отправить пользователю. Отдельный процесс
для бота не нужен.
"""

from html import escape
from typing import Any

OPEN_BUTTON_TEXT = "Открыть парковку"
MENU_BUTTON_TEXT = "Парковка"

type Update = dict[str, Any]
type BotMethod = dict[str, Any]


def open_app_keyboard(webapp_url: str) -> dict:
    button = {"text": OPEN_BUTTON_TEXT, "web_app": {"url": webapp_url}}
    return {"inline_keyboard": [[button]]}


def greeting(first_name: str) -> str:
    # В имени бывает только прочерк или эмодзи — тогда здороваемся без имени.
    if any(char.isalpha() for char in first_name):
        return f"Привет, {escape(first_name)}!"
    return "Привет!"


def welcome_text(first_name: str, user_id: int) -> str:
    return (
        f"{greeting(first_name)} Это <b>IT Parking</b> — сервис парковки.\n\n"
        "Здесь можно поставить машину, забрать её и посмотреть историю стоянок.\n"
        f"Ваш Telegram ID: <code>{user_id}</code>"
    )


def handle_update(update: Update, webapp_url: str) -> BotMethod | None:
    """Возвращает метод Bot API, который нужно выполнить в ответ на сообщение."""
    message = update.get("message")
    if not message or "text" not in message:
        return None

    user = message.get("from", {})
    if message["text"].startswith("/start"):
        text = welcome_text(user.get("first_name", ""), user.get("id", 0))
    else:
        text = "Всё управление парковкой — в приложении."

    return {
        "method": "sendMessage",
        "chat_id": message["chat"]["id"],
        "text": text,
        "parse_mode": "HTML",
        "reply_markup": open_app_keyboard(webapp_url),
    }
