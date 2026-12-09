from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, PositiveInt

from .models import SpotType


class ParkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    license_plate: str = Field(min_length=1, max_length=20)
    vehicle_size: SpotType


class LeaveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    license_plate: str = Field(min_length=1, max_length=20)


class SpotCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    number: PositiveInt
    type: SpotType


class HistoryFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    all: bool = False
    limit: int = Field(default=50, ge=1, le=200)


class RegisterForm(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    email: str = Field(max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=8, max_length=128)


class LoginForm(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class UserSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str | None
    is_admin: bool


class SpotSchema(BaseModel):
    number: int
    type: SpotType
    is_free: bool
    is_mine: bool
    license_plate: str | None
    started_at: datetime | None


class GarageSchema(BaseModel):
    spots: list[SpotSchema]
    free: dict[SpotType, int]


class ParkingSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    spot_number: int
    spot_type: SpotType
    license_plate: str
    started_at: datetime
    ended_at: datetime | None
    duration_minutes: int
    is_active: bool
