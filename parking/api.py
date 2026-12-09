from flask import Blueprint, abort, current_app, g, request, session
from flask.views import MethodView
from pydantic import ValidationError
from werkzeug.exceptions import HTTPException

from .models import Parking, SpotType, User
from .pricing import parking_cost
from .repository import ParkingRepository
from .schemas import (
    GarageSchema,
    HistoryFilters,
    LeaveRequest,
    ParkingSchema,
    ParkRequest,
    SpotCreate,
    SpotSchema,
    UserSchema,
)
from .service import (
    InvalidPlateError,
    NotAllowedError,
    ParkingError,
    ParkingService,
    SpotNotFoundError,
    VehicleNotParkedError,
)
from .telegram import InitDataError, validate_init_data
from .users import UserService

api = Blueprint("api", __name__, url_prefix="/api")

ERROR_CODES: dict[type[ParkingError], int] = {
    SpotNotFoundError: 404,
    VehicleNotParkedError: 404,
    NotAllowedError: 403,
    InvalidPlateError: 422,
}


@api.before_request
def authenticate():
    users = UserService(ParkingRepository(g.db_session))
    scheme, _, init_data = request.headers.get("Authorization", "").partition(" ")
    if scheme.lower() == "tma" and init_data:
        g.user = login_by_telegram(users, init_data)
    else:
        user_id = session.get("user_id")
        g.user = users.get(user_id) if user_id is not None else None
        if g.user is None:
            abort(401, description="Войдите в аккаунт")
    g.is_admin = g.user.is_admin


def login_by_telegram(users: UserService, init_data: str) -> User:
    bot_token = current_app.config["BOT_TOKEN"]
    if not bot_token:
        abort(401, description="Вход через Telegram не настроен")
    try:
        telegram_user = validate_init_data(init_data, bot_token)
    except InitDataError as error:
        abort(401, description=str(error))
    is_admin = telegram_user.id in current_app.config["ADMIN_IDS"]
    return users.login_telegram(telegram_user, is_admin=is_admin)


@api.errorhandler(ValidationError)
def handle_validation_error(error):
    return {"errors": error.errors(include_context=False, include_input=False)}, 422


@api.errorhandler(ParkingError)
def handle_parking_error(error):
    return {"error": str(error)}, ERROR_CODES.get(type(error), 409)


@api.errorhandler(HTTPException)
def handle_http_error(error):
    return {"error": error.description}, error.code


def require_admin():
    if not g.is_admin:
        abort(403, description="Это может делать только администратор")


def parking_to_schema(parking: Parking) -> ParkingSchema:
    return ParkingSchema(
        id=parking.id,
        spot_number=parking.spot.number,
        spot_type=parking.spot.type,
        license_plate=parking.license_plate,
        started_at=parking.started_at,
        ended_at=parking.ended_at,
        duration_minutes=parking.duration_minutes,
        cost=parking_cost(parking),
        is_active=parking.is_active,
    )


class ServiceView(MethodView):
    def dispatch_request(self, **kwargs):
        self.service = ParkingService(ParkingRepository(g.db_session))
        return super().dispatch_request(**kwargs)


class MeView(ServiceView):
    def get(self):
        return UserSchema.model_validate(g.user).model_dump(mode="json")


class GarageView(ServiceView):
    def get(self):
        spots = []
        for item in self.service.garage_state():
            parking = item.parking
            is_mine = parking is not None and parking.user_id == g.user.id
            license_plate = started_at = cost = None
            # Чужие номера машин видит только администратор.
            if parking is not None and (is_mine or g.is_admin):
                license_plate = parking.license_plate
                started_at = parking.started_at
                cost = parking_cost(parking)
            spots.append(
                SpotSchema(
                    number=item.spot.number,
                    type=item.spot.type,
                    is_free=item.is_free,
                    is_mine=is_mine,
                    license_plate=license_plate,
                    started_at=started_at,
                    cost=cost,
                )
            )
        free = {spot_type: self.service.get_available_spots(spot_type) for spot_type in SpotType}
        return GarageSchema(spots=spots, free=free).model_dump(mode="json")


class ParkingListView(ServiceView):
    def post(self):
        data = ParkRequest.model_validate(request.get_json(silent=True) or {})
        parking = self.service.park_vehicle(
            data.license_plate, data.vehicle_size, user_id=g.user.id
        )
        return parking_to_schema(parking).model_dump(mode="json"), 201


class LeaveView(ServiceView):
    def post(self):
        data = LeaveRequest.model_validate(request.get_json(silent=True) or {})
        parking = self.service.leave(data.license_plate, user_id=g.user.id, is_admin=g.is_admin)
        return parking_to_schema(parking).model_dump(mode="json")


class HistoryView(ServiceView):
    def get(self):
        filters = HistoryFilters.model_validate(request.args.to_dict())
        if filters.all:
            require_admin()
        user_id = None if filters.all else g.user.id
        parkings = self.service.history(user_id=user_id, plate=filters.plate, limit=filters.limit)
        return [parking_to_schema(parking).model_dump(mode="json") for parking in parkings]


class SpotListView(ServiceView):
    def post(self):
        require_admin()
        data = SpotCreate.model_validate(request.get_json(silent=True) or {})
        spot = self.service.add_parking_spot(data.number, data.type)
        return {"number": spot.number, "type": spot.type}, 201


class DefaultSpotsView(ServiceView):
    def post(self):
        require_admin()
        created = self.service.create_default_spots()
        return {"created": [spot.number for spot in created]}, 201


class SpotDetailView(ServiceView):
    def delete(self, number):
        require_admin()
        self.service.remove_parking_spot(number)
        return "", 204


api.add_url_rule("/me", view_func=MeView.as_view("me"))
api.add_url_rule("/garage", view_func=GarageView.as_view("garage"))
api.add_url_rule("/parkings", view_func=ParkingListView.as_view("parkings"))
api.add_url_rule("/parkings/leave", view_func=LeaveView.as_view("leave"))
api.add_url_rule("/parkings/history", view_func=HistoryView.as_view("history"))
api.add_url_rule("/spots", view_func=SpotListView.as_view("spots"))
api.add_url_rule("/spots/default", view_func=DefaultSpotsView.as_view("default_spots"))
api.add_url_rule("/spots/<int:number>", view_func=SpotDetailView.as_view("spot"))
