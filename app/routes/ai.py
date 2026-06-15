from flask import Blueprint

from app.controllers import ai_controller

ai_bp = Blueprint("ai", __name__, url_prefix="/ai")


@ai_bp.get("/")
def insights():
    return ai_controller.insights()


@ai_bp.get("/insights")
def insights_page():
    return ai_controller.insights()


@ai_bp.get("/prediction")
def prediction():
    return ai_controller.prediction()


@ai_bp.get("/forecast")
def forecast():
    return ai_controller.forecast()


@ai_bp.get("/recommendations")
def recommendations():
    return ai_controller.recommendations()


@ai_bp.get("/anomaly")
def anomaly():
    return ai_controller.anomaly()
