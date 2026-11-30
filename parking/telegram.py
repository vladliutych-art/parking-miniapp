"""Проверка данных, которые Telegram передаёт в Mini App (initData).

Документация: https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app
"""

import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode

DEFAULT_MAX_AGE_SECONDS = 24 * 60 * 60


class InitDataError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class TelegramUser:
    id: int
    first_name: str
    username: str | None = None


def _secret_key(bot_token: str) -> bytes:
    return hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()


def sign_init_data(fields: dict[str, str], bot_token: str) -> str:
    """Подписывает поля так же, как это делает Telegram. Нужна для тестов."""
    data_check_string = "\n".join(f"{key}={value}" for key, value in sorted(fields.items()))
    signature = hmac.new(
        _secret_key(bot_token), data_check_string.encode(), hashlib.sha256
    ).hexdigest()
    return urlencode({**fields, "hash": signature})


def validate_init_data(
    init_data: str,
    bot_token: str,
    *,
    max_age: int = DEFAULT_MAX_AGE_SECONDS,
    now: float | None = None,
) -> TelegramUser:
    if not init_data:
        raise InitDataError("Нет данных Telegram")

    fields = dict(parse_qsl(init_data, keep_blank_values=True))
    received_hash = fields.pop("hash", None)
    if received_hash is None:
        raise InitDataError("Нет подписи Telegram")

    data_check_string = "\n".join(f"{key}={value}" for key, value in sorted(fields.items()))
    expected_hash = hmac.new(
        _secret_key(bot_token), data_check_string.encode(), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(expected_hash, received_hash):
        raise InitDataError("Подпись Telegram не сходится")

    try:
        auth_date = int(fields["auth_date"])
    except (KeyError, ValueError):
        raise InitDataError("Нет даты авторизации") from None
    current_time = time.time() if now is None else now
    if current_time - auth_date > max_age:
        raise InitDataError("Данные Telegram устарели, откройте приложение заново")

    try:
        user = json.loads(fields["user"])
        return TelegramUser(
            id=int(user["id"]),
            first_name=user.get("first_name", ""),
            username=user.get("username"),
        )
    except (KeyError, ValueError, TypeError):
        raise InitDataError("Нет данных пользователя") from None
