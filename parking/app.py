import os
from pathlib import Path

import click
from dotenv import load_dotenv
from flask import Flask, current_app, g
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from .api import api
from .pages import pages
from .telegram_api import setup_bot
from .webhook import webhook

PROJECT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DATABASE_URL = f"sqlite:///{PROJECT_DIR / 'parking.db'}"


def parse_admin_ids(value: str) -> frozenset[int]:
    return frozenset(int(item) for item in value.replace(" ", "").split(",") if item)


def create_app(config: dict | None = None) -> Flask:
    load_dotenv(PROJECT_DIR / ".env")

    app = Flask(__name__)
    app.config.update(
        BOT_TOKEN=os.environ.get("BOT_TOKEN", ""),
        ADMIN_IDS=parse_admin_ids(os.environ.get("ADMIN_IDS", "")),
        DATABASE_URL=os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL),
        PUBLIC_URL=os.environ.get("PUBLIC_URL", ""),
        WEBHOOK_SECRET=os.environ.get("WEBHOOK_SECRET", ""),
    )
    if config:
        app.config.update(config)
    if not app.config["BOT_TOKEN"]:
        raise RuntimeError("Не задан BOT_TOKEN: впишите его в файл .env")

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
        if not public_url or not secret:
            raise click.ClickException("Задайте PUBLIC_URL и WEBHOOK_SECRET в .env")
        setup_bot(current_app.config["BOT_TOKEN"], public_url, secret)
        click.echo(f"Бот настроен: {public_url}")

    app.register_blueprint(api)
    app.register_blueprint(pages)
    app.register_blueprint(webhook)
    return app
