from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from .models import User
from .repository import ParkingRepository
from .telegram import TelegramUser

MIN_PASSWORD_LENGTH = 8


class UserError(Exception):
    """Базовая ошибка пользователей."""


class EmailTakenError(UserError):
    pass


class WeakPasswordError(UserError):
    pass


class WrongCredentialsError(UserError):
    pass


class UserNotFoundError(UserError):
    pass


class UserService:
    def __init__(self, repository: ParkingRepository):
        self._repo = repository

    def get(self, user_id: int) -> User | None:
        return self._repo.get_user(user_id)

    def register(self, name: str, email: str, password: str) -> User:
        email = email.strip().lower()
        if len(password) < MIN_PASSWORD_LENGTH:
            raise WeakPasswordError(f"Пароль должен быть не короче {MIN_PASSWORD_LENGTH} символов")
        if self._repo.get_user_by_email(email) is not None:
            raise EmailTakenError("Пользователь с таким email уже есть")
        user = User(name=name.strip(), email=email, password_hash=generate_password_hash(password))
        try:
            return self._repo.save_user(user)
        except IntegrityError:
            # Кто-то зарегистрировал этот email одновременно с нами.
            self._repo.session.rollback()
            raise EmailTakenError("Пользователь с таким email уже есть") from None

    def authenticate(self, email: str, password: str) -> User:
        user = self._repo.get_user_by_email(email.strip().lower())
        # Одна ошибка на оба случая: так нельзя узнать, какие email зарегистрированы.
        if user is None or not check_password_hash(user.password_hash or "", password):
            raise WrongCredentialsError("Неверный email или пароль")
        return user

    def login_telegram(self, telegram_user: TelegramUser, *, is_admin: bool = False) -> User:
        user = self._repo.get_user_by_telegram_id(telegram_user.id)
        if user is None:
            user = User(
                name=telegram_user.first_name or "Без имени",
                telegram_id=telegram_user.id,
                is_admin=is_admin,
            )
            return self._repo.save_user(user)
        if is_admin and not user.is_admin:
            user.is_admin = True
            self._repo.save_user(user)
        return user

    def make_admin(self, email: str) -> User:
        user = self._repo.get_user_by_email(email.strip().lower())
        if user is None:
            raise UserNotFoundError(f"Пользователя {email} нет")
        user.is_admin = True
        return self._repo.save_user(user)