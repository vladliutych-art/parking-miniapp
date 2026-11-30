import random
import secrets

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from parking.models import SpotType, mapper_registry
from parking.repository import ParkingRepository
from parking.service import ParkingService


@pytest.fixture
def db_session():
    engine = create_engine("sqlite://")
    mapper_registry.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


@pytest.fixture
def service(db_session):
    return ParkingService(repository=ParkingRepository(db_session))


@pytest.fixture
def spot_number():
    return random.randint(1, 100)


@pytest.fixture
def spot_type():
    return random.choice(list(SpotType))


@pytest.fixture
def license_plate():
    letters = "".join(secrets.choice("ABEKMHOPCTX") for _ in range(2))
    return f"{random.randint(1000, 9999)} {letters}-7"
