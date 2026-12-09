from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from .models import Parking, Spot, SpotType, User


class ParkingRepository:
    def __init__(self, session: Session):
        self.session = session

    def get_user(self, user_id: int) -> User | None:
        return self.session.get(User, user_id)

    def get_user_by_email(self, email: str) -> User | None:
        return self.session.scalar(select(User).where(User.email == email))

    def get_user_by_telegram_id(self, telegram_id: int) -> User | None:
        return self.session.scalar(select(User).where(User.telegram_id == telegram_id))

    def save_user(self, user: User) -> User:
        self.session.add(user)
        self.session.commit()
        return user

    def list_spots(self) -> list[Spot]:
        statement = select(Spot).order_by(Spot.number)
        return self.session.scalars(statement).all()

    def get_spot_by_number(self, number: int) -> Spot | None:
        return self.session.scalar(select(Spot).where(Spot.number == number))

    def add_spot(self, spot: Spot) -> Spot:
        self.session.add(spot)
        self.session.commit()
        return spot

    def delete_spot(self, spot: Spot) -> None:
        self.session.delete(spot)
        self.session.commit()

    def list_active_parkings(self) -> list[Parking]:
        statement = select(Parking).where(Parking.ended_at.is_(None))
        return self.session.scalars(statement).all()

    def get_active_parking(self, license_plate: str) -> Parking | None:
        statement = (
            select(Parking)
            .where(Parking.license_plate == license_plate, Parking.ended_at.is_(None))
            .options(joinedload(Parking.spot))
        )
        return self.session.scalar(statement)

    def get_spot_active_parking(self, spot_id: int) -> Parking | None:
        statement = select(Parking).where(Parking.spot_id == spot_id, Parking.ended_at.is_(None))
        return self.session.scalar(statement)

    def find_free_spot(self, spot_type: SpotType) -> Spot | None:
        busy_spots = select(Parking.spot_id).where(Parking.ended_at.is_(None))
        statement = (
            select(Spot)
            .where(Spot.type == spot_type, Spot.id.not_in(busy_spots))
            .order_by(Spot.number)
            .limit(1)
        )
        return self.session.scalar(statement)

    def count_free_spots(self, spot_type: SpotType) -> int:
        busy_spots = select(Parking.spot_id).where(Parking.ended_at.is_(None))
        statement = select(func.count(Spot.id)).where(
            Spot.type == spot_type, Spot.id.not_in(busy_spots)
        )
        return self.session.scalar(statement)

    def start_parking(self, parking: Parking) -> Parking:
        self.session.add(parking)
        self.session.commit()
        return parking

    def finish_parking(self, parking: Parking, ended_at: datetime, cost: int) -> Parking:
        parking.ended_at = ended_at
        parking.cost = cost
        self.session.commit()
        return parking

    def list_history(
        self, *, user_id: int | None = None, plate: str = "", limit: int = 50
    ) -> list[Parking]:
        statement = select(Parking).options(joinedload(Parking.spot))
        if user_id is not None:
            statement = statement.where(Parking.user_id == user_id)
        if plate:
            # Номер в базе хранится как 1234 AB-7: сравниваем без пробела и дефиса.
            compact = func.replace(func.replace(Parking.license_plate, " ", ""), "-", "")
            statement = statement.where(compact.contains(plate, autoescape=True))
        statement = statement.order_by(Parking.started_at.desc(), Parking.id.desc()).limit(limit)
        return self.session.scalars(statement).all()
