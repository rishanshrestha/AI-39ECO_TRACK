"""AI API routes for EcoTrack."""
from __future__ import annotations

from flask import jsonify
from flask_login import current_user, login_required

from app.routes.ai import ai_bp
from app.utils.eco_tips_service import get_or_generate_tips, invalidate_tips_cache
from app.utils.recommendation_engine import get_recommendations


@ai_bp.get("/eco-tips")
@login_required
def eco_tips():
    payload = get_or_generate_tips(int(current_user.id))
    return jsonify(payload)


@ai_bp.post("/eco-tips/regenerate")
@login_required
def eco_tips_regenerate():
    user_id = int(current_user.id)
    invalidate_tips_cache(user_id)
    payload = get_or_generate_tips(user_id)
    return jsonify(payload)


@ai_bp.get("/recommendations/data", endpoint="recommendations_data")
@login_required
def recommendations():
    payload = get_recommendations(int(current_user.id))
    response = jsonify(payload)
    response.headers["Cache-Control"] = "no-cache"
    return response

