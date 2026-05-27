from flask import Blueprint

from app.controllers import industry_controller

industry_bp = Blueprint("industry", __name__, url_prefix="/industry")


@industry_bp.get("/")
def dashboard():
    return industry_controller.dashboard()
