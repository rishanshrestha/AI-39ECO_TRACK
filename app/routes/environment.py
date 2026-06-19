from flask import Blueprint

from app.controllers import environment_controller

environment_bp = Blueprint("environment", __name__, url_prefix="/environment")


@environment_bp.get("/")
@environment_bp.get("/aqi")
def aqi_live():
    return environment_controller.aqi_live()
