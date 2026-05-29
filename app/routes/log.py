"""Meal logging routes."""
from flask import Blueprint
from flask_login import login_required

from app.controllers import log_controller

log_bp = Blueprint("log", __name__, url_prefix="/log")


@log_bp.get("/meal")
@login_required
def log_meal():
    return log_controller.log_meal_page()


@log_bp.post("/meal")
@login_required
def log_meal_submit():
    return log_controller.submit_meal_log()
