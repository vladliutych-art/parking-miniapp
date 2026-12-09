import math

from .models import Parking, SpotType

# Деньги считаем в копейках целым числом:
# у float бывают ошибки вроде 0.1 + 0.2 = 0.30000000000000004.
FREE_MINUTES = 15
HOURLY_RATES: dict[SpotType, int] = {
    SpotType.COMPACT: 150,
    SpotType.REGULAR: 200,
    SpotType.LARGE: 300,
}


def calculate_cost(spot_type: SpotType, minutes: int) -> int:
    """Стоимость в копейках: первые 15 минут бесплатно, дальше за каждый начатый час."""
    if minutes <= FREE_MINUTES:
        return 0
    hours = math.ceil(minutes / 60)
    return hours * HOURLY_RATES[spot_type]


def parking_cost(parking: Parking) -> int:
    """Сохранённая сумма, а для стоящей машины или старой записи — по текущему тарифу."""
    if parking.cost is not None:
        return parking.cost
    return calculate_cost(parking.spot.type, parking.duration_minutes)