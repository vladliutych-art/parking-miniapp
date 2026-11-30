from parking.bot import OPEN_BUTTON_TEXT, open_app_keyboard, welcome_text
from parking.run import TUNNEL_URL_PATTERN


def test_open_app_keyboard__ok():
    keyboard = open_app_keyboard("https://example.trycloudflare.com")
    button = keyboard.inline_keyboard[0][0]
    assert button.text == OPEN_BUTTON_TEXT
    assert button.web_app.url == "https://example.trycloudflare.com"


def test_welcome_text__shows_user_id():
    assert "<code>42</code>" in welcome_text("Влад", 42)


def test_welcome_text__escapes_name():
    text = welcome_text("<b>Хакер</b>", 1)
    assert "<b>Хакер</b>" not in text
    assert "&lt;b&gt;Хакер&lt;/b&gt;" in text


def test_welcome_text__without_letters_in_name():
    assert welcome_text("-", 1).startswith("Привет! Это")


def test_tunnel_url_pattern__ok():
    line = "INF |  https://quiet-river-abc-123.trycloudflare.com                    |"
    assert TUNNEL_URL_PATTERN.search(line).group(0) == "https://quiet-river-abc-123.trycloudflare.com"
