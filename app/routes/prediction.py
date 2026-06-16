"""Root prediction routes for EcoTrack."""
from __future__ import annotations

from flask import Blueprint, jsonify
from flask_login import current_user, login_required

from app.controllers import ai_controller
from app.utils.forecast import build_prediction_page_context


prediction_bp = Blueprint("prediction", __name__)


@prediction_bp.get("/prediction")
@login_required
def prediction_page():
    return ai_controller.prediction()


@prediction_bp.get("/api/prediction/summary")
@login_required
def prediction_summary():
    try:
        context = build_prediction_page_context(int(current_user.id))
        summary = {
            key: context.get(key)
            for key in (
                "next_30_avg",
                "next_90_avg",
                "next_180_avg",
                "trend_pct",
                "trend_direction",
                "annual_projection",
                "vs_global_avg_pct",
                "vs_global_direction",
                "peak_day",
                "peak_kg",
                "lowest_day",
                "lowest_kg",
                "days_above_global",
                "days_below_global",
                "category_breakdown",
            )
        }
        category_breakdown = summary.get("category_breakdown") or {}
        if category_breakdown:
            ranked = sorted(category_breakdown.items(), key=lambda item: float(item[1] or 0))
            summary["best_category"] = ranked[0][0]
            summary["worst_category"] = ranked[-1][0]
        else:
            summary["best_category"] = "transport"
            summary["worst_category"] = "transport"
        return jsonify(summary)
    except Exception:
        return jsonify(
            {
                "next_30_avg": 0.0,
                "next_90_avg": 0.0,
                "next_180_avg": 0.0,
                "trend_pct": 0.0,
                "trend_direction": "down",
                "annual_projection": 0.0,
                "vs_global_avg_pct": 0.0,
                "vs_global_direction": "below",
                "peak_day": None,
                "peak_kg": 0.0,
                "lowest_day": None,
                "lowest_kg": 0.0,
                "days_above_global": 0,
                "days_below_global": 0,
                "category_breakdown": {key: 0.0 for key in ("transport", "electricity", "food", "other")},
                "best_category": "transport",
                "worst_category": "transport",
            }
        )
