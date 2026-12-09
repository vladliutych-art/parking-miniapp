from datetime import UTC, datetime
from enum import StrEnum, auto

from sqlalchemy import BigInteger, ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column, registry, relationship

mapper_registry = registry()


def utc_now() -> datetime:
    """Текущее время в UTC без часового пояса: SQLite пояс не хранит."""
    return datetime.now(UTC).replace(tzinfo=None)


class SpotType(StrEnum):
    COMPACT = auto()
    REGULAR = auto()
    LARGE = auto()


@mapper_registry.mapped_as_dataclass
class User:
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, init=False)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str | None] = mapped_column(String(255), unique=True, default=None)
    password_hash: Mapped[str | None] = mapped_column(String(255), default=None)
    telegram_id: Mapped[int | None] = mapped_column(BigInteger, unique=True, default=None)
    is_admin: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default_factory=utc_now)


@mapper_registry.mapped_as_dataclass
class Spot:
    __tablename__ = "spots"

    id: Mapped[int] = mapped_column(primary_key=True, init=False)
    number: Mapped[int] = mapped_column(unique=True)
    type: Mapped[SpotType] = mapped_column(String(10))
    parkings: Mapped[list["Parking"]] = relationship(
        back_populates="spot",
        cascade="all, delete-orphan",
        default_factory=list,
        repr=False,
    )


@mapper_registry.mapped_as_dataclass
class Parking:
    __tablename__ = "parkings"
    __table_args__ = (
        # На одном месте может стоять только одна машина,
        # и одна машина не может стоять на двух местах сразу.
        Index(
            "ix_parkings_active_spot",
            "spot_id",
            unique=True,
            sqlite_where=text("ended_at IS NULL"),
        ),
        Index(
            "ix_parkings_active_plate",
            "license_plate",
            unique=True,
            sqlite_where=text("ended_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, init=False)
    spot_id: Mapped[int] = mapped_column(ForeignKey("spots.id", ondelete="CASCADE"))
    license_plate: Mapped[str] = mapped_column(String(20))
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), default=None)
    started_at: Mapped[datetime] = mapped_column(default_factory=utc_now)
    ended_at: Mapped[datetime | None] = mapped_column(default=None)
    # Итог в копейках, записывается при выезде.
    cost: Mapped[int | None] = mapped_column(default=None)
    spot: Mapped[Spot] = relationship(back_populates="parkings", init=False, repr=False)

    @property
    def is_active(self) -> bool:
        return self.ended_at is None

    @property
    def duration_minutes(self) -> int:
        finish = self.ended_at or utc_now()
        return int((finish - self.started_at).total_seconds() // 60)
