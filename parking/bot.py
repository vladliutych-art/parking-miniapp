import logging
from html import escape

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    MenuButtonWebApp,
    Message,
    WebAppInfo,
)

logger = logging.getLogger(__name__)

OPEN_BUTTON_TEXT = "Открыть парковку"


def open_app_keyboard(webapp_url: str) -> InlineKeyboardMarkup:
    button = InlineKeyboardButton(text=OPEN_BUTTON_TEXT, web_app=WebAppInfo(url=webapp_url))
    return InlineKeyboardMarkup(inline_keyboard=[[button]])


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


def create_dispatcher(webapp_url: str) -> Dispatcher:
    dispatcher = Dispatcher()

    @dispatcher.message(CommandStart())
    async def start(message: Message):
        user = message.from_user
        if user is None:
            return
        logger.info("Команда /start от пользователя %s", user.id)
        await message.answer(
            welcome_text(user.first_name, user.id),
            reply_markup=open_app_keyboard(webapp_url),
        )

    @dispatcher.message(F.text)
    async def any_text(message: Message):
        await message.answer(
            "Всё управление парковкой — в приложении.",
            reply_markup=open_app_keyboard(webapp_url),
        )

    return dispatcher


async def run_bot(token: str, webapp_url: str) -> None:
    bot = Bot(token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    await bot.set_chat_menu_button(
        menu_button=MenuButtonWebApp(text="Парковка", web_app=WebAppInfo(url=webapp_url))
    )
    logger.info("Бот запущен, мини-апп: %s", webapp_url)
    await create_dispatcher(webapp_url).start_polling(bot)
