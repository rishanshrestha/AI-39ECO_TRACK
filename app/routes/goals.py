from __future__ import annotations

from flask import Blueprint, jsonify, request
from flask_login import login_required

from app.controllers import goal_controller
from app.extensions import csrf

goals_bp = Blueprint("goals", __name__, url_prefix="/goals")


@goals_bp.get("")
@login_required
def goals_page():
    return goal_controller.render_goals_page()








@goals_bp.get("/progress")
@login_required
def progress():
    payload = goal_controller.build_progress_payload(award_badges=True)
    return jsonify(payload)







@goals_bp.post("/target")
@csrf.exempt
@login_required
def set_target():
    body = request.get_json(silent=True) or request.form or {}
    try:
        payload = goal_controller.update_target(None, body.get("target_kg"))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(payload)



