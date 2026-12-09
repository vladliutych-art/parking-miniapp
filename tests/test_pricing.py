import pytest

from parking.models import SpotType
from parking.pricing import calculate_cost


@pytest.mark.parametrize(
    ("minutes", "cost"),
    [(0, 0), (15, 0), (16, 200), (60, 200), (61, 400), (65, 400), (120, 400), (121, 600)],
)
def test_calculate_cost__regular_ok(minutes, cost):
    assert calculate_cost(SpotType.REGULAR, minutes) == cost


@pytest.mark.parametrize(
    ("spot_type", "cost"),
    [(SpotType.COMPACT, 150), (SpotType.REGULAR, 200), (SpotType.LARGE, 300)],
)
def test_calculate_cost__depends_on_size_ok(spot_type, cost):
    assert calculate_cost(spot_type, 30) == cost
