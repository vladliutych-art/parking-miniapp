from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
from pydantic import ValidationError

from .repository import ParkingRepository
from .schemas import LoginForm, RegisterForm
from .users import UserError, UserService

auth = Blueprint("auth", __name__)

FIELD_NAMES = {"name": "Имя", "email": "Email", "password": "Пароль"}


def user_service() -> UserService:
    return UserService(ParkingRepository(g.db_session))


def flash_validation_errors(error: ValidationError) -> None:
    for item in error.errors():
        field = FIELD_NAMES.get(str(item["loc"][0]), "Поле")
        flash(f"{field}: проверьте значение")


@auth.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("register.html")
    try:
        form = RegisterForm.model_validate(request.form.to_dict())
        user = user_service().register(form.name, form.email, form.password)
    except ValidationError as error:
        flash_validation_errors(error)
        return render_template("register.html", form=request.form), 422
    except UserError as error:
        flash(str(error))
        return render_template("register.html", form=request.form), 409
    session.clear()
    session["user_id"] = user.id
    return redirect(url_for("pages.index"), code=303)


@auth.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")
    try:
        form = LoginForm.model_validate(request.form.to_dict())
        user = user_service().authenticate(form.email, form.password)
    except (ValidationError, UserError):
        flash("Неверный email или пароль")
        return render_template("login.html", form=request.form), 401
    session.clear()
    session["user_id"] = user.id
    return redirect(url_for("pages.index"), code=303)


@auth.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth.login"), code=303)