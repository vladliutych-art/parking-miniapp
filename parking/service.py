import re
from dataclasses import dataclass

from sqlalchemy.exc import IntegrityError

from .models import Parking, Spot, SpotType, utc_now
from .pricing import calculate_cost
from .repository import ParkingRepository

type SpotNumber = int
type LicensePlate = str

# Белорусский номер легкового автомобиля: 1234 AB-7.
# Буквы — те, что одинаково пишутся латиницей и кириллицей.
PLATE_PATTERN = re.compile(r"^(\d{4})([ABEIKMHOPCTX]{2})([1-8])$")
CYRILLIC_TO_LATIN = str.maketrans("АВЕІКМНОРСТХ", "ABEIKMHOPCTX")

SPOT_TYPE_PLURAL = {
    SpotType.COMPACT: "малые",
    SpotType.REGULAR: "обычные",
    SpotType.LARGE: "большие",
}

# Стандартная парковка: 4 малых, 6 обычных и 2 больших места.
DEFAULT_LAYOUT: list[tuple[int, SpotType]] = [
    *((number, SpotType.COMPACT) for number in range(1, 5)),
    *((number, SpotType.REGULAR) for number in range(5, 11)),
    *((number, SpotType.LARGE) for number in range(11, 13)),
]


class ParkingError(Exception):
    """Базовая ошибка сервиса парковки."""


class SpotAlreadyExistsError(ParkingError):
    pass


class SpotNotFoundError(ParkingError):
    pass


class SpotOccupiedError(ParkingError):
    pass


class NoFreeSpotError(ParkingError):
    pass


class VehicleAlreadyParkedError(ParkingError):
    pass


class VehicleNotParkedError(ParkingError):
    pass


class InvalidPlateError(ParkingError):
    pass


class NotAllowedError(ParkingError):
    pass


@dataclass
class SpotState:
    spot: Spot
    parking: Parking | None

    @property
    def is_free(self) -> bool:
        return self.parking is None


def normalize_plate(license_plate: str) -> LicensePlate:
    """Приводит номер к виду 1234 AB-7: заглавные латинские буквы, пробел и дефис."""
    compact = re.sub(r"[\s\-]", "", license_plate.upper().translate(CYRILLIC_TO_LATIN))
    match = PLATE_PATTERN.fullmatch(compact)
    if match is None:
        raise InvalidPlateError("Введите номер в формате 1234 AB-7")
    digits, letters, region = match.groups()
    return f"{digits} {letters}-{region}"


def plate_search_key(text: str) -> str:
    """Часть номера для поиска: заглавные латинские буквы и цифры без пробелов и дефисов."""
    return re.sub(r"[\s\-]", "", text.upper().translate(CYRILLIC_TO_LATIN))


class ParkingService:
    def __init__(self, repository: ParkingRepository):
        self._repo = repository

    def add_parking_spot(self, number: SpotNumber, spot_type: SpotType) -> Spot:
        if number <= 0:
            raise ValueError("Номер места должен быть больше нуля")
        if self._repo.get_spot_by_number(number) is not None:
            raise SpotAlreadyExistsError(f"Место {number} уже есть")
        try:
            return self._repo.add_spot(Spot(number=number, type=spot_type))
        except IntegrityError:
            # Такое же место добавили одновременно с нами.
            self._repo.session.rollback()
            raise SpotAlreadyExistsError(f"Место {number} уже есть") from None

    def create_default_spots(self) -> list[Spot]:
        """Создаёт стандартную парковку; уже существующие номера пропускает."""
        created = []
        for number, spot_type in DEFAULT_LAYOUT:
            if self._repo.get_spot_by_number(number) is None:
                created.append(self._repo.add_spot(Spot(number=number, type=spot_type)))
        return created

    def remove_parking_spot(self, number: SpotNumber) -> None:
        spot = self._get_spot(number)
        if self._repo.get_spot_active_parking(spot.id) is not None:
            raise SpotOccupiedError(f"Место {number} занято, его нельзя удалить")
        self._repo.delete_spot(spot)

    def park_vehicle(
        self,
        license_plate: str,
        vehicle_size: SpotType,
        *,
        user_id: int | None = None,
    ) -> Parking:
        plate = normalize_plate(license_plate)
        if self._repo.get_active_parking(plate) is not None:
            raise VehicleAlreadyParkedError(f"Машина {plate} уже на парковке")

        spot = self._repo.find_free_spot(vehicle_size)
        if spot is None:
            raise NoFreeSpotError(self._no_free_spot_message(vehicle_size))

        parking = Parking(spot_id=spot.id, license_plate=plate, user_id=user_id)
        try:
            return self._repo.start_parking(parking)
        except IntegrityError:
            # Кто-то занял это место или поставил эту машину одновременно с нами.
            self._repo.session.rollback()
            raise SpotOccupiedError("Место только что заняли, попробуйте ещё раз") from None

    def leave(
        self,
        license_plate: str,
        *,
        user_id: int | None = None,
        is_admin: bool = False,
    ) -> Parking:
        plate = normalize_plate(license_plate)
        parking = self._repo.get_active_parking(plate)
        if parking is None:
            raise VehicleNotParkedError(f"Машины {plate} нет на парковке")
        if user_id is not None and not is_admin and parking.user_id != user_id:
            raise NotAllowedError("Забрать можно только свою машину")
        ended_at = utc_now()
        minutes = int((ended_at - parking.started_at).total_seconds() // 60)
        cost = calculate_cost(parking.spot.type, minutes)
        return self._repo.finish_parking(parking, ended_at=ended_at, cost=cost)

    def get_available_spots(self, spot_type: SpotType) -> int:
        return self._repo.count_free_spots(spot_type)

    def get_parked_vehicle(self, license_plate: str) -> SpotNumber:
        plate = normalize_plate(license_plate)
        parking = self._repo.get_active_parking(plate)
        if parking is None:
            raise VehicleNotParkedError(f"Машины {plate} нет на парковке")
        return parking.spot.number

    def garage_state(self) -> list[SpotState]:
        active = {parking.spot_id: parking for parking in self._repo.list_active_parkings()}
        return [
            SpotState(spot=spot, parking=active.get(spot.id)) for spot in self._repo.list_spots()
        ]

    def history(
        self, *, user_id: int | None = None, plate: str = "", limit: int = 50
    ) -> list[Parking]:
        return self._repo.list_history(user_id=user_id, plate=plate_search_key(plate), limit=limit)

    def _no_free_spot_message(self, vehicle_size: SpotType) -> str:
        if not self._repo.list_spots():
            return "Парковка ещё не настроена: мест пока нет"
        other = [
            f"{SPOT_TYPE_PLURAL[spot_type]} — {count}"
            for spot_type in SpotType
            if spot_type != vehicle_size and (count := self._repo.count_free_spots(spot_type))
        ]
        message = f"Все {SPOT_TYPE_PLURAL[vehicle_size]} места заняты."
        if other:
            return f"{message} Свободны: {', '.join(other)}."
        return f"{message} Свободных мест сейчас нет совсем."

    def _get_spot(self, number: SpotNumber) -> Spot:
        spot = self._repo.get_spot_by_number(number)
        if spot is None:
            raise SpotNotFoundError(f"Места {number} нет")
        return spot
