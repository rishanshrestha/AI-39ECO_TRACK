from flask import Blueprint
from flask_login import login_required

from app.controllers import dashboard_controller

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.get("/")
def landing():
    return dashboard_controller.landing()


@dashboard_bp.get("/dashboard")
@login_required
def dashboard():
    return dashboard_controller.dashboard()
