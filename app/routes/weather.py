from flask import Blueprint

from app.controllers import weather_controller

weather_bp = Blueprint("weather", __name__, url_prefix="/weather")


@weather_bp.get("/health")
def health():
    return weather_controller.health()
