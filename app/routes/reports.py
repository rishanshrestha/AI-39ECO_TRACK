from flask import Blueprint

from app.controllers import report_controller

reports_bp = Blueprint("reports", __name__, url_prefix="/reports")


@reports_bp.get("/")
def index():
    return report_controller.index()
