from flask import Blueprint

from app.controllers.reports_controller import reports_page

reports_bp = Blueprint("reports", __name__, url_prefix="/reports")


@reports_bp.get("/")
def index():
    return reports_page()
