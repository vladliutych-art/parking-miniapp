import os
from pathlib import Path

import click
from dotenv import load_dotenv
from flask import Flask, current_app, g
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from .api import api
from .auth import auth
from .pages import pages
from .repository import ParkingRepository
from .telegram_api import setup_bot
from .users import UserError, UserService
from .webhook import webhook

PROJECT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DATABASE_URL = f"sqlite:///{PROJECT_DIR / 'parking.db'}"


def parse_admin_ids(value: str) -> frozenset[int]:
    return frozenset(int(item) for item in value.replace(" ", "").split(",") if item)


def create_app(config: dict | None = None) -> Flask:
    load_dotenv(PROJECT_DIR / ".env")

    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY", ""),
        SESSION_COOKIE_SAMESITE="Lax",
        BOT_TOKEN=os.environ.get("BOT_TOKEN", ""),
        ADMIN_IDS=parse_admin_ids(os.environ.get("ADMIN_IDS", "")),
        DATABASE_URL=os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL),
        PUBLIC_URL=os.environ.get("PUBLIC_URL", ""),
        WEBHOOK_SECRET=os.environ.get("WEBHOOK_SECRET", ""),
    )
    if config:
        app.config.update(config)
    if not app.config["SECRET_KEY"]:
        raise RuntimeError("Не задан SECRET_KEY: впишите его в файл .env")

    engine = app.config.get("ENGINE") or create_engine(app.config["DATABASE_URL"])
    app.extensions["parking_session_factory"] = sessionmaker(bind=engine)

    @app.before_request
    def open_database_session():
        g.db_session = app.extensions["parking_session_factory"]()

    @app.teardown_appcontext
    def close_database_session(error):
        db_session = g.pop("db_session", None)
        if db_session is not None:
            db_session.close()

    @app.cli.command("setup-bot")
    def setup_bot_command():
        """Направить сообщения бота на PUBLIC_URL и поставить кнопку меню."""
        public_url = current_app.config["PUBLIC_URL"]
        secret = current_app.config["WEBHOOK_SECRET"]
        if not current_app.config["BOT_TOKEN"] or not public_url or not secret:
            raise click.ClickException("Задайте BOT_TOKEN, PUBLIC_URL и WEBHOOK_SECRET в .env")
        setup_bot(current_app.config["BOT_TOKEN"], public_url, secret)
        click.echo(f"Бот настроен: {public_url}")

    @app.cli.command("create-admin")
    @click.argument("email")
    def create_admin_command(email):
        """Сделать пользователя с этим email администратором."""
        db_session = app.extensions["parking_session_factory"]()
        try:
            user = UserService(ParkingRepository(db_session)).make_admin(email)
        except UserError as error:
            raise click.ClickException(str(error)) from None
        finally:
            db_session.close()
        click.echo(f"{user.name} теперь администратор")

    app.register_blueprint(api)
    app.register_blueprint(auth)
    app.register_blueprint(pages)
    app.register_blueprint(webhook)
    return app
