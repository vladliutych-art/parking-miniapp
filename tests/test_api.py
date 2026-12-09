import json
import time
from datetime import UTC, datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from parking.app import create_app
from parking.models import mapper_registry
from parking.telegram import sign_init_data

BOT_TOKEN = "123456:TEST-TOKEN"
ADMIN_ID = 1
USER_ID = 2
OTHER_USER_ID = 3
WEBHOOK_SECRET = "test-webhook-secret"


def make_init_data(user_id: int, *, auth_date: int | None = None, token: str = BOT_TOKEN) -> str:
    fields = {
        "auth_date": str(auth_date or int(time.time())),
        "user": json.dumps({"id": user_id, "first_name": f"User {user_id}"}),
    }
    return sign_init_data(fields, token)


def auth(user_id: int) -> dict[str, str]:
    return {"Authorization": f"tma {make_init_data(user_id)}"}


@pytest.fixture
def client():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    mapper_registry.metadata.create_all(engine)
    app = create_app(
        {
            "SECRET_KEY": "test-secret-key",
            "BOT_TOKEN": BOT_TOKEN,
            "ADMIN_IDS": {ADMIN_ID},
            "ENGINE": engine,
            "PUBLIC_URL": "https://itparking.example.com",
            "WEBHOOK_SECRET": WEBHOOK_SECRET,
        }
    )
    return app.test_client()


@pytest.fixture
def garage(client):
    for number, spot_type in [(1, "compact"), (2, "regular"), (3, "regular"), (4, "large")]:
        response = client.post(
            "/api/spots", json={"number": number, "type": spot_type}, headers=auth(ADMIN_ID)
        )
        assert response.status_code == 201
    return client


def test_index_page__ok(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "telegram-web-app.js" in response.get_data(as_text=True)


START_UPDATE = {
    "update_id": 1,
    "message": {
        "message_id": 1,
        "chat": {"id": USER_ID, "type": "private"},
        "from": {"id": USER_ID, "first_name": "Влад"},
        "text": "/start",
    },
}


def test_webhook__start_ok(client):
    response = client.post(
        "/telegram/webhook",
        json=START_UPDATE,
        headers={"X-Telegram-Bot-Api-Secret-Token": WEBHOOK_SECRET},
    )
    data = response.get_json()
    assert response.status_code == 200
    assert data["method"] == "sendMessage"
    assert data["chat_id"] == USER_ID
    button = data["reply_markup"]["inline_keyboard"][0][0]
    assert button["web_app"]["url"] == "https://itparking.example.com/"


def test_webhook__wrong_secret_error(client):
    response = client.post(
        "/telegram/webhook",
        json=START_UPDATE,
        headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"},
    )
    assert response.status_code == 403


def test_webhook__no_secret_error(client):
    assert client.post("/telegram/webhook", json=START_UPDATE).status_code == 403


def test_webhook__ignored_update_ok(client):
    response = client.post(
        "/telegram/webhook",
        json={"update_id": 2},
        headers={"X-Telegram-Bot-Api-Secret-Token": WEBHOOK_SECRET},
    )
    assert response.status_code == 200
    assert response.get_json() == {}


def test_me__ok(client):
    response = client.get("/api/me", headers=auth(USER_ID))
    assert response.status_code == 200
    data = response.get_json()
    assert data["name"] == f"User {USER_ID}"
    assert data["email"] is None
    assert data["is_admin"] is False


def test_me__admin_ok(client):
    assert client.get("/api/me", headers=auth(ADMIN_ID)).get_json()["is_admin"] is True


def test_me__no_init_data_error(client):
    response = client.get("/api/me")
    assert response.status_code == 401
    assert response.get_json()["error"] == "Войдите в аккаунт"


def test_me__wrong_signature_error(client):
    init_data = make_init_data(USER_ID, token="999:OTHER-TOKEN")
    response = client.get("/api/me", headers={"Authorization": f"tma {init_data}"})
    assert response.status_code == 401
    assert "не сходится" in response.get_json()["error"]


def test_me__expired_error(client):
    init_data = make_init_data(USER_ID, auth_date=int(time.time()) - 2 * 24 * 60 * 60)
    response = client.get("/api/me", headers={"Authorization": f"tma {init_data}"})
    assert response.status_code == 401
    assert "устарели" in response.get_json()["error"]


def test_garage__ok(garage):
    response = garage.get("/api/garage", headers=auth(USER_ID))
    data = response.get_json()
    assert response.status_code == 200
    assert [spot["number"] for spot in data["spots"]] == [1, 2, 3, 4]
    assert data["free"] == {"compact": 1, "regular": 2, "large": 1}


def test_garage__hides_other_plates(garage):
    garage.post(
        "/api/parkings",
        json={"license_plate": "1111 AB-7", "vehicle_size": "regular"},
        headers=auth(OTHER_USER_ID),
    )
    spots = garage.get("/api/garage", headers=auth(USER_ID)).get_json()["spots"]
    taken = next(spot for spot in spots if not spot["is_free"])
    assert taken["license_plate"] is None
    assert taken["is_mine"] is False

    admin_spots = garage.get("/api/garage", headers=auth(ADMIN_ID)).get_json()["spots"]
    assert next(spot for spot in admin_spots if not spot["is_free"])["license_plate"] == "1111 AB-7"


def test_park_vehicle__ok(garage):
    response = garage.post(
        "/api/parkings",
        json={"license_plate": "1234 ab-7", "vehicle_size": "large"},
        headers=auth(USER_ID),
    )
    data = response.get_json()
    assert response.status_code == 201
    assert data["spot_number"] == 4
    assert data["license_plate"] == "1234 AB-7"
    assert data["is_active"] is True


def test_park_vehicle__time_in_utc(garage):
    response = garage.post(
        "/api/parkings",
        json={"license_plate": "1234 AB-7", "vehicle_size": "large"},
        headers=auth(USER_ID),
    )
    started_at = datetime.fromisoformat(response.get_json()["started_at"])
    assert started_at.utcoffset() is not None
    assert abs((datetime.now(UTC) - started_at).total_seconds()) < 60


def test_park_vehicle__no_spot_error(garage):
    headers = auth(USER_ID)
    garage.post(
        "/api/parkings",
        json={"license_plate": "1111 AB-7", "vehicle_size": "large"},
        headers=headers,
    )
    response = garage.post(
        "/api/parkings",
        json={"license_plate": "2222 AB-7", "vehicle_size": "large"},
        headers=headers,
    )
    assert response.status_code == 409
    assert response.get_json()["error"] == (
        "Все большие места заняты. Свободны: малые — 1, обычные — 2."
    )


def test_default_spots__ok(client):
    response = client.post("/api/spots/default", headers=auth(ADMIN_ID))
    assert response.status_code == 201
    assert response.get_json()["created"] == list(range(1, 13))


def test_default_spots__not_admin_error(client):
    response = client.post("/api/spots/default", headers=auth(USER_ID))
    assert response.status_code == 403


def test_park_vehicle__validation_error(garage):
    response = garage.post(
        "/api/parkings",
        json={"license_plate": "1234 AB-7", "vehicle_size": "huge"},
        headers=auth(USER_ID),
    )
    assert response.status_code == 422


def test_park_vehicle__invalid_plate_error(garage):
    response = garage.post(
        "/api/parkings",
        json={"license_plate": "!!", "vehicle_size": "large"},
        headers=auth(USER_ID),
    )
    assert response.status_code == 422


def test_leave__ok(garage):
    headers = auth(USER_ID)
    garage.post(
        "/api/parkings",
        json={"license_plate": "1111 AB-7", "vehicle_size": "compact"},
        headers=headers,
    )
    response = garage.post(
        "/api/parkings/leave", json={"license_plate": "1111 AB-7"}, headers=headers
    )
    assert response.status_code == 200
    assert response.get_json()["is_active"] is False


def test_leave__other_user_error(garage):
    garage.post(
        "/api/parkings",
        json={"license_plate": "1111 AB-7", "vehicle_size": "compact"},
        headers=auth(OTHER_USER_ID),
    )
    response = garage.post(
        "/api/parkings/leave", json={"license_plate": "1111 AB-7"}, headers=auth(USER_ID)
    )
    assert response.status_code == 403


def test_leave__not_parked_error(garage):
    response = garage.post(
        "/api/parkings/leave", json={"license_plate": "1111 AB-7"}, headers=auth(USER_ID)
    )
    assert response.status_code == 404


def test_history__own_only(garage):
    garage.post(
        "/api/parkings",
        json={"license_plate": "1111 AB-7", "vehicle_size": "regular"},
        headers=auth(USER_ID),
    )
    garage.post(
        "/api/parkings",
        json={"license_plate": "2222 AB-7", "vehicle_size": "regular"},
        headers=auth(OTHER_USER_ID),
    )
    history = garage.get("/api/parkings/history", headers=auth(USER_ID)).get_json()
    assert [item["license_plate"] for item in history] == ["1111 AB-7"]


def test_history__all_for_admin_ok(garage):
    garage.post(
        "/api/parkings",
        json={"license_plate": "1111 AB-7", "vehicle_size": "regular"},
        headers=auth(USER_ID),
    )
    response = garage.get("/api/parkings/history?all=true", headers=auth(ADMIN_ID))
    assert response.status_code == 200
    assert len(response.get_json()) == 1


def test_history__all_for_user_error(garage):
    response = garage.get("/api/parkings/history?all=true", headers=auth(USER_ID))
    assert response.status_code == 403


def park(client, plate: str, user_id: int):
    client.post(
        "/api/parkings",
        json={"license_plate": plate, "vehicle_size": "regular"},
        headers=auth(user_id),
    )


def search_history(client, user_id: int, **params):
    return client.get("/api/parkings/history", query_string=params, headers=auth(user_id))


def test_history_search__part_of_plate_ok(garage):
    park(garage, "1111 AB-7", USER_ID)
    park(garage, "2222 AB-7", USER_ID)
    history = search_history(garage, USER_ID, plate="1111").get_json()
    assert [item["license_plate"] for item in history] == ["1111 AB-7"]


@pytest.mark.parametrize("plate", ["ab-7", "1111ab7", "1111 АВ", " 11 "])
def test_history_search__ignores_case_and_separators_ok(garage, plate):
    park(garage, "1111 AB-7", USER_ID)
    history = search_history(garage, USER_ID, plate=plate).get_json()
    assert len(history) == 1


def test_history_search__not_found_ok(garage):
    park(garage, "1111 AB-7", USER_ID)
    assert search_history(garage, USER_ID, plate="9999").get_json() == []


def test_history_search__other_user_car_hidden(garage):
    park(garage, "2222 AB-7", OTHER_USER_ID)
    assert search_history(garage, USER_ID, plate="2222").get_json() == []


def test_history_search__all_for_admin_ok(garage):
    park(garage, "2222 AB-7", OTHER_USER_ID)
    history = search_history(garage, ADMIN_ID, all="true", plate="2222").get_json()
    assert [item["license_plate"] for item in history] == ["2222 AB-7"]


def test_cost__in_garage_and_history_ok(garage):
    park(garage, "1111 AB-7", USER_ID)
    spots = garage.get("/api/garage", headers=auth(USER_ID)).get_json()["spots"]
    assert [spot["cost"] for spot in spots if spot["is_mine"]] == [0]
    response = garage.post(
        "/api/parkings/leave", json={"license_plate": "1111 AB-7"}, headers=auth(USER_ID)
    )
    assert response.get_json()["cost"] == 0
    history = search_history(garage, USER_ID).get_json()
    assert history[0]["cost"] == 0


def test_cost__hidden_for_other_users_car(garage):
    park(garage, "2222 AB-7", OTHER_USER_ID)
    spots = garage.get("/api/garage", headers=auth(USER_ID)).get_json()["spots"]
    assert all(spot["cost"] is None for spot in spots)


def test_history_search__too_long_error(garage):
    response = search_history(garage, USER_ID, plate="1" * 21)
    assert response.status_code == 422


def test_add_spot__not_admin_error(client):
    response = client.post(
        "/api/spots", json={"number": 1, "type": "compact"}, headers=auth(USER_ID)
    )
    assert response.status_code == 403


def test_add_spot__double_registry_error(garage):
    response = garage.post(
        "/api/spots", json={"number": 1, "type": "large"}, headers=auth(ADMIN_ID)
    )
    assert response.status_code == 409


def test_delete_spot__ok(garage):
    response = garage.delete("/api/spots/1", headers=auth(ADMIN_ID))
    assert response.status_code == 204
    data = garage.get("/api/garage", headers=auth(ADMIN_ID)).get_json()
    assert [spot["number"] for spot in data["spots"]] == [2, 3, 4]


def test_delete_spot__occupied_error(garage):
    garage.post(
        "/api/parkings",
        json={"license_plate": "1111 AB-7", "vehicle_size": "compact"},
        headers=auth(USER_ID),
    )
    response = garage.delete("/api/spots/1", headers=auth(ADMIN_ID))
    assert response.status_code == 409


def test_delete_spot__not_found_error(garage):
    response = garage.delete("/api/spots/99", headers=auth(ADMIN_ID))
    assert response.status_code == 404


def register(client, email: str = "anna@example.com", password: str = "secret-pass"):
    return client.post(
        "/register", data={"name": "Анна", "email": email, "password": password}
    )


def test_register__ok(client):
    response = register(client)
    assert response.status_code == 303
    me = client.get("/api/me").get_json()
    assert me["name"] == "Анна"
    assert me["email"] == "anna@example.com"


def test_register__email_taken_error(client):
    register(client)
    client.post("/logout")
    response = register(client, email="ANNA@example.com")
    assert response.status_code == 409
    assert "уже есть" in response.get_data(as_text=True)


def test_register__short_password_error(client):
    response = register(client, password="123")
    assert response.status_code == 422


def test_login__ok(client):
    register(client)
    client.post("/logout")
    response = client.post(
        "/login", data={"email": "anna@example.com", "password": "secret-pass"}
    )
    assert response.status_code == 303
    assert client.get("/api/me").status_code == 200


def test_login__wrong_password_error(client):
    register(client)
    client.post("/logout")
    response = client.post(
        "/login", data={"email": "anna@example.com", "password": "wrong-pass"}
    )
    assert response.status_code == 401
    assert client.get("/api/me").status_code == 401


def test_logout__ok(client):
    register(client)
    response = client.post("/logout")
    assert response.status_code == 303
    assert client.get("/api/me").status_code == 401


def test_web_user_parks_and_leaves__ok(garage):
    register(garage)
    response = garage.post(
        "/api/parkings", json={"license_plate": "1234 AB-7", "vehicle_size": "regular"}
    )
    assert response.status_code == 201
    response = garage.post("/api/parkings/leave", json={"license_plate": "1234 AB-7"})
    assert response.status_code == 200


def test_web_user_cannot_take_telegram_car_error(garage):
    garage.post(
        "/api/parkings",
        json={"license_plate": "1111 AB-7", "vehicle_size": "regular"},
        headers=auth(USER_ID),
    )
    register(garage)
    response = garage.post("/api/parkings/leave", json={"license_plate": "1111 AB-7"})
    assert response.status_code == 403