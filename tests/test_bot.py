from parking.bot import OPEN_BUTTON_TEXT, handle_update, open_app_keyboard, welcome_text
from parking.run import TUNNEL_URL_PATTERN

WEBAPP_URL = "https://itparking.example.com/"


def make_message(text: str, first_name: str = "Влад") -> dict:
    return {
        "update_id": 1,
        "message": {
            "message_id": 10,
            "chat": {"id": 42, "type": "private"},
            "from": {"id": 42, "first_name": first_name},
            "text": text,
        },
    }


def test_open_app_keyboard__ok():
    button = open_app_keyboard(WEBAPP_URL)["inline_keyboard"][0][0]
    assert button == {"text": OPEN_BUTTON_TEXT, "web_app": {"url": WEBAPP_URL}}


def test_welcome_text__shows_user_id():
    assert "<code>42</code>" in welcome_text("Влад", 42)


def test_welcome_text__escapes_name():
    text = welcome_text("<b>Хакер</b>", 1)
    assert "<b>Хакер</b>" not in text
    assert "&lt;b&gt;Хакер&lt;/b&gt;" in text


def test_welcome_text__without_letters_in_name():
    assert welcome_text("-", 1).startswith("Привет! Это")


def test_handle_update__start_ok():
    reply = handle_update(make_message("/start"), WEBAPP_URL)
    assert reply["method"] == "sendMessage"
    assert reply["chat_id"] == 42
    assert "Привет, Влад!" in reply["text"]
    assert reply["reply_markup"] == open_app_keyboard(WEBAPP_URL)


def test_handle_update__any_text_ok():
    reply = handle_update(make_message("привет"), WEBAPP_URL)
    assert reply["text"] == "Всё управление парковкой — в приложении."


def test_handle_update__not_message():
    assert handle_update({"update_id": 1, "edited_message": {}}, WEBAPP_URL) is None


def test_tunnel_url_pattern__ok():
    line = "INF |  https://quiet-river-abc-123.trycloudflare.com                    |"
    assert (
        TUNNEL_URL_PATTERN.search(line).group(0) == "https://quiet-river-abc-123.trycloudflare.com"
    )
