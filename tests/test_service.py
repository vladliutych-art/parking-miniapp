from datetime import timedelta
from itertools import cycle

import pytest
from sqlalchemy.exc import IntegrityError

from parking.models import Parking, SpotType
from parking.service import (
    InvalidPlateError,
    NoFreeSpotError,
    NotAllowedError,
    ParkingService,
    SpotAlreadyExistsError,
    SpotNotFoundError,
    SpotOccupiedError,
    VehicleAlreadyParkedError,
    VehicleNotParkedError,
    normalize_plate,
)


def test_add_parking_spot__ok(service: ParkingService, spot_number: int, spot_type: SpotType):
    service.add_parking_spot(spot_number, spot_type)
    assert service.get_available_spots(spot_type) == 1


def test_add_parking_spots__ok(service: ParkingService):
    for spot_number, spot_type in zip(range(1, 31), cycle(SpotType)):
        service.add_parking_spot(spot_number, spot_type)
    assert service.get_available_spots(SpotType.COMPACT) == 10
    assert service.get_available_spots(SpotType.REGULAR) == 10
    assert service.get_available_spots(SpotType.LARGE) == 10


def test_add_parking_spot__double_registry_error(
    service: ParkingService, spot_number: int, spot_type: SpotType
):
    service.add_parking_spot(spot_number, spot_type)
    other_spot_type = next(st for st in SpotType if st != spot_type)
    with pytest.raises(SpotAlreadyExistsError, match="уже есть"):
        service.add_parking_spot(spot_number, other_spot_type)


def test_add_parking_spot__wrong_number_error(service: ParkingService, spot_type: SpotType):
    with pytest.raises(ValueError, match="больше нуля"):
        service.add_parking_spot(0, spot_type)


def test_park_vehicle__ok(
    service: ParkingService, spot_number: int, spot_type: SpotType, license_plate: str
):
    service.add_parking_spot(spot_number, spot_type)
    service.park_vehicle(license_plate, spot_type)
    assert service.get_parked_vehicle(license_plate) == spot_number
    assert service.get_available_spots(spot_type) == 0


def test_park_vehicles__ok(service: ParkingService, spot_type: SpotType):
    for spot_number in range(1, 11):
        service.add_parking_spot(spot_number, spot_type)
    first = service.park_vehicle("1111 AB-7", spot_type)
    second = service.park_vehicle("2222 AB-7", spot_type)
    assert first.spot_id != second.spot_id
    assert service.get_available_spots(spot_type) == 8


def test_park_vehicle__takes_spot_of_its_size(service: ParkingService):
    service.add_parking_spot(1, SpotType.COMPACT)
    service.add_parking_spot(2, SpotType.LARGE)
    parking = service.park_vehicle("1234 AB-7", SpotType.LARGE)
    assert parking.spot.number == 2


def test_park_vehicle__no_spot_error(
    service: ParkingService, spot_type: SpotType, license_plate: str
):
    with pytest.raises(NoFreeSpotError, match="ещё не настроена"):
        service.park_vehicle(license_plate, spot_type)


def test_park_vehicle__no_spot_of_size_error(service: ParkingService):
    service.add_parking_spot(1, SpotType.REGULAR)
    service.add_parking_spot(2, SpotType.COMPACT)
    service.add_parking_spot(3, SpotType.COMPACT)
    service.park_vehicle("1111 AB-7", SpotType.REGULAR)
    with pytest.raises(NoFreeSpotError) as error:
        service.park_vehicle("2222 AB-7", SpotType.REGULAR)
    assert str(error.value) == "Все обычные места заняты. Свободны: малые — 2."


def test_park_vehicle__garage_full_error(service: ParkingService):
    service.add_parking_spot(1, SpotType.LARGE)
    service.park_vehicle("1111 AB-7", SpotType.LARGE)
    with pytest.raises(NoFreeSpotError, match="Свободных мест сейчас нет совсем"):
        service.park_vehicle("2222 AB-7", SpotType.LARGE)


def test_create_default_spots__ok(service: ParkingService):
    created = service.create_default_spots()
    assert [spot.number for spot in created] == list(range(1, 13))
    assert service.get_available_spots(SpotType.COMPACT) == 4
    assert service.get_available_spots(SpotType.REGULAR) == 6
    assert service.get_available_spots(SpotType.LARGE) == 2


def test_create_default_spots__keeps_existing(service: ParkingService):
    service.add_parking_spot(5, SpotType.LARGE)
    created = service.create_default_spots()
    assert 5 not in [spot.number for spot in created]
    assert service.get_available_spots(SpotType.LARGE) == 3
    assert service.create_default_spots() == []


def test_park_vehicle__double_registry_error(
    service: ParkingService, spot_type: SpotType, license_plate: str
):
    service.add_parking_spot(1, spot_type)
    service.add_parking_spot(2, spot_type)
    service.park_vehicle(license_plate, spot_type)
    with pytest.raises(VehicleAlreadyParkedError, match="уже на парковке"):
        service.park_vehicle(license_plate.lower(), spot_type)


def test_park_vehicle__invalid_plate_error(service: ParkingService, spot_type: SpotType):
    service.add_parking_spot(1, spot_type)
    with pytest.raises(InvalidPlateError, match="1234 AB-7"):
        service.park_vehicle("!!", spot_type)


def test_park_vehicle__same_spot_twice_in_db_error(db_session, service: ParkingService):
    service.add_parking_spot(1, SpotType.REGULAR)
    first = service.park_vehicle("1111 AB-7", SpotType.REGULAR)
    db_session.add(Parking(spot_id=first.spot_id, license_plate="2222 AB-7"))
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_leave__ok(
    service: ParkingService, spot_number: int, spot_type: SpotType, license_plate: str
):
    service.add_parking_spot(spot_number, spot_type)
    service.park_vehicle(license_plate, spot_type)
    parking = service.leave(license_plate)
    assert parking.ended_at is not None
    assert not parking.is_active
    assert service.get_available_spots(spot_type) == 1


def test_leave__saves_cost_ok(service: ParkingService):
    service.add_parking_spot(1, SpotType.REGULAR)
    parking = service.park_vehicle("1111 AB-7", SpotType.REGULAR)
    parking.started_at -= timedelta(minutes=65)
    parking = service.leave("1111 AB-7")
    assert parking.cost == 400


def test_leave__free_minutes_ok(service: ParkingService):
    service.add_parking_spot(1, SpotType.REGULAR)
    service.park_vehicle("1111 AB-7", SpotType.REGULAR)
    assert service.leave("1111 AB-7").cost == 0


def test_leave__spot_can_be_taken_again(service: ParkingService, spot_type: SpotType):
    service.add_parking_spot(1, spot_type)
    service.park_vehicle("1111 AB-7", spot_type)
    service.leave("1111 AB-7")
    parking = service.park_vehicle("2222 AB-7", spot_type)
    assert parking.spot.number == 1


def test_leave__by_admin_ok(service: ParkingService, spot_type: SpotType):
    service.add_parking_spot(1, spot_type)
    service.park_vehicle("1111 AB-7", spot_type, user_id=10)
    parking = service.leave("1111 AB-7", user_id=99, is_admin=True)
    assert not parking.is_active


def test_leave__other_user_error(service: ParkingService, spot_type: SpotType):
    service.add_parking_spot(1, spot_type)
    service.park_vehicle("1111 AB-7", spot_type, user_id=10)
    with pytest.raises(NotAllowedError, match="только свою"):
        service.leave("1111 AB-7", user_id=20)


def test_leave__not_parked_error(service: ParkingService, license_plate: str):
    with pytest.raises(VehicleNotParkedError, match="нет на парковке"):
        service.leave(license_plate)


def test_remove_parking_spot__ok(service: ParkingService, spot_number: int, spot_type: SpotType):
    service.add_parking_spot(spot_number, spot_type)
    service.remove_parking_spot(spot_number)
    assert service.get_available_spots(spot_type) == 0


def test_remove_parking_spot__occupied_error(
    service: ParkingService, spot_number: int, spot_type: SpotType, license_plate: str
):
    service.add_parking_spot(spot_number, spot_type)
    service.park_vehicle(license_plate, spot_type)
    with pytest.raises(SpotOccupiedError, match="занято"):
        service.remove_parking_spot(spot_number)


def test_remove_parking_spot__not_found_error(service: ParkingService, spot_number: int):
    with pytest.raises(SpotNotFoundError, match="нет"):
        service.remove_parking_spot(spot_number)


def test_garage_state__ok(service: ParkingService, license_plate: str):
    service.add_parking_spot(2, SpotType.REGULAR)
    service.add_parking_spot(1, SpotType.REGULAR)
    service.park_vehicle(license_plate, SpotType.REGULAR)
    state = service.garage_state()
    assert [item.spot.number for item in state] == [1, 2]
    assert not state[0].is_free
    assert state[1].is_free


def test_history__ok(service: ParkingService, spot_type: SpotType):
    service.add_parking_spot(1, spot_type)
    service.park_vehicle("1111 AB-7", spot_type, user_id=10)
    service.leave("1111 AB-7")
    service.park_vehicle("2222 AB-7", spot_type, user_id=20)
    assert len(service.history()) == 2
    assert [p.license_plate for p in service.history(user_id=10)] == ["1111 AB-7"]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1234 AB-7", "1234 AB-7"),
        ("1234 ab-7", "1234 AB-7"),
        ("1234ab7", "1234 AB-7"),
        ("  1234   AB 7 ", "1234 AB-7"),
        ("6367 ав 7", "6367 AB-7"),
        ("0001 ІХ-5", "0001 IX-5"),
    ],
)
def test_normalize_plate__ok(raw: str, expected: str):
    assert normalize_plate(raw) == expected


@pytest.mark.parametrize(
    "raw",
    ["", "12", "1234$AB", "x" * 20, "123 AB-7", "1234 AB-9", "1234 ZZ-7", "А123ВС 77"],
)
def test_normalize_plate__invalid_error(raw: str):
    with pytest.raises(InvalidPlateError):
        normalize_plate(raw)
