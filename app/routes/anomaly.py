from __future__ import annotations

from flask import Blueprint, jsonify
from flask_login import current_user, login_required

from app.controllers import ai_controller
from app.utils.anomaly import get_anomaly_summary, get_anomalies


anomaly_bp = Blueprint("anomaly", __name__)


@anomaly_bp.get("/anomaly")
@login_required
def anomaly_page():
    return ai_controller.anomaly()


@anomaly_bp.get("/api/anomalies")
@login_required
def anomalies_api():
    return jsonify(get_anomalies(int(current_user.id)))


@anomaly_bp.get("/api/anomalies/summary")
@login_required
def anomaly_summary_api():
    return jsonify(get_anomaly_summary(int(current_user.id)))
