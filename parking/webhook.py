import hmac

from flask import Blueprint, abort, current_app, request

from .bot import handle_update

webhook = Blueprint("webhook", __name__, url_prefix="/telegram")


@webhook.post("/webhook")
def telegram_webhook():
    secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    expected = current_app.config["WEBHOOK_SECRET"]
    if not expected or not hmac.compare_digest(secret, expected):
        abort(403)

    update = request.get_json(silent=True) or {}
    webapp_url = current_app.config["PUBLIC_URL"].rstrip("/") + "/"
    reply = handle_update(update, webapp_url)
    return reply or {}
