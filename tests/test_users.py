import pytest

from parking.repository import ParkingRepository
from parking.telegram import TelegramUser
from parking.users import (
    EmailTakenError,
    UserNotFoundError,
    UserService,
    WeakPasswordError,
    WrongCredentialsError,
)


@pytest.fixture
def users(db_session):
    return UserService(ParkingRepository(db_session))


def test_register__ok(users):
    user = users.register(" Анна ", " Anna@Example.com ", "secret-pass")
    assert user.id is not None
    assert user.name == "Анна"
    assert user.email == "anna@example.com"
    assert user.password_hash != "secret-pass"


def test_register__email_taken_error(users):
    users.register("Анна", "anna@example.com", "secret-pass")
    with pytest.raises(EmailTakenError):
        users.register("Другая Анна", "ANNA@example.com", "other-pass")


def test_register__weak_password_error(users):
    with pytest.raises(WeakPasswordError):
        users.register("Анна", "anna@example.com", "1234567")


def test_authenticate__ok(users):
    created = users.register("Анна", "anna@example.com", "secret-pass")
    assert users.authenticate("ANNA@example.com", "secret-pass") == created


@pytest.mark.parametrize(
    ("email", "password"),
    [("anna@example.com", "wrong-pass"), ("nobody@example.com", "secret-pass")],
)
def test_authenticate__wrong_credentials_error(users, email, password):
    users.register("Анна", "anna@example.com", "secret-pass")
    with pytest.raises(WrongCredentialsError):
        users.authenticate(email, password)


def test_login_telegram__creates_user_once(users):
    telegram_user = TelegramUser(id=777, first_name="Влад")
    first = users.login_telegram(telegram_user)
    second = users.login_telegram(telegram_user)
    assert first.id == second.id
    assert first.telegram_id == 777
    assert first.is_admin is False


def test_login_telegram__admin_ok(users):
    user = users.login_telegram(TelegramUser(id=1, first_name="Админ"), is_admin=True)
    assert user.is_admin is True


def test_make_admin__ok(users):
    users.register("Анна", "anna@example.com", "secret-pass")
    assert users.make_admin("anna@example.com").is_admin is True


def test_make_admin__not_found_error(users):
    with pytest.raises(UserNotFoundError):
        users.make_admin("nobody@example.com")