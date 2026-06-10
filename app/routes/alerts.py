from flask import Blueprint
from flask_login import current_user, login_required

from app.controllers import alerts_controller

alerts_bp = Blueprint("alerts", __name__)


@alerts_bp.get("/alerts")
@alerts_bp.get("/environment/alerts")
@login_required
def alerts():
    return alerts_controller.alerts_page(current_user.id)


@alerts_bp.post("/alerts/mark-read/<int:alert_id>")
@login_required
def mark_alert_read(alert_id: int):
    return alerts_controller.mark_alert_read(current_user.id, alert_id)


@alerts_bp.post("/alerts/resolve/<int:alert_id>")
@login_required
def resolve_alert(alert_id: int):
    return alerts_controller.resolve_alert(current_user.id, alert_id)


@alerts_bp.post("/alerts/mark-all-read")
@login_required
def mark_all_read():
    return alerts_controller.mark_all_read(current_user.id)


@alerts_bp.post("/alerts/dismiss/<int:alert_id>")
@login_required
def dismiss_alert(alert_id: int):
    return alerts_controller.dismiss_alert(current_user.id, alert_id)


@alerts_bp.get("/alerts/count")
@login_required
def alerts_count():
    return alerts_controller.alerts_count_json(current_user.id)


@alerts_bp.post("/alerts/generate")
@login_required
def generate_alerts():
    alerts_controller.check_and_generate_alerts(current_user.id)
    return alerts_controller.alerts_count_json(current_user.id)
