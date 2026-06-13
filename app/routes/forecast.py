from __future__ import annotations

import json

from flask import Blueprint, current_app, jsonify, render_template
from flask_login import current_user, login_required

from app.utils.forecast import build_forecast_page_context, get_forecast_summary


forecast_bp = Blueprint("forecast", __name__)


@forecast_bp.get("/forecast")
@login_required
def forecast_page():
    try:
        context = build_forecast_page_context(int(current_user.id))
    except Exception:
        current_app.logger.exception("Forecast page route failed; using fallback empty state")
        context = {
            "actuals": [],
            "predictions": [],
            "predicted_avg": 0.0,
            "trend_pct": 0.0,
            "trend_direction": "down",
            "annual_projection": 0.0,
            "vs_global_avg_pct": 0.0,
            "vs_global_direction": "below",
            "vs_global_delta": 0.0,
            "actuals_json": "[]",
            "predictions_json": "[]",
            "today": "",
            "chart_today": "",
            "chart_min": "",
            "chart_max": "",
            "chart_actuals": [],
            "chart_predictions": [],
            "chart_prediction_upper": [],
            "chart_prediction_lower": [],
            "forecast_meta": {},
            "no_data": True,
        }
    context["actuals_json"] = json.dumps(context.get("actuals", []), default=str)
    context["predictions_json"] = json.dumps(context.get("predictions", []), default=str)
    return render_template("ai/forecast.html", **context)


@forecast_bp.get("/api/forecast/summary")
@login_required
def forecast_summary():
    try:
        return jsonify(get_forecast_summary(int(current_user.id)))
    except Exception:
        current_app.logger.exception("Forecast summary route failed; returning fallback payload")
        return jsonify(
            {
                "predicted_avg": 0.0,
                "trend_pct": 0.0,
                "trend_direction": "down",
                "annual_projection": 0.0,
                "vs_global_avg_pct": 0.0,
                "vs_global_direction": "below",
                "vs_global_delta": 0.0,
            }
        )
