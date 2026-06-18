from __future__ import annotations

import json

from flask import Blueprint, current_app, jsonify, render_template, request
from flask_login import current_user, login_required

from app.utils.forecast import build_forecast_page_context, build_monthly_forecast_api_payload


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
        payload = build_monthly_forecast_api_payload(int(current_user.id), request.args.get("period"))
        global_avg = float(payload.get("global_avg", 13.7) or 13.7)
        vs_global_delta = float(payload.get("vs_global_avg", 0.0) or 0.0)
        return jsonify(
            {
                "predicted_avg": payload.get("predicted_avg", 0.0),
                "trend_pct": payload.get("trend_pct", 0.0),
                "trend_direction": payload.get("trend_direction", "down"),
                "annual_projection": payload.get("annual_projection", 0.0),
                "vs_global_avg_pct": round(abs((vs_global_delta / global_avg) * 100) if global_avg else 0.0, 1),
                "vs_global_direction": "above" if vs_global_delta > 0 else "below",
                "vs_global_delta": vs_global_delta,
                "updated_at": payload.get("updated_at"),
                "no_data": payload.get("no_data", False),
            }
        )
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
                "updated_at": "",
                "no_data": True,
            }
        )


@forecast_bp.get("/api/forecast")
@login_required
def forecast_api():
    try:
        return jsonify(build_monthly_forecast_api_payload(int(current_user.id), request.args.get("period")))
    except Exception:
        current_app.logger.exception("Forecast API route failed; returning fallback payload")
        return jsonify(
            {
                "months": ["Jan", "Feb", "Mar", "Apr", "May", "Jun"],
                "history": [None] * 6,
                "forecast": [None] * 6,
                "upper_bound": [None] * 6,
                "lower_bound": [None] * 6,
                "global_avg": 13.7,
                "predicted_avg": 0.0,
                "trend_pct": 0.0,
                "trend_direction": "down",
                "annual_projection": 0.0,
                "vs_global_avg": -13.7,
                "vs_global_avg_pct": 100.0,
                "updated_at": "",
                "no_data": True,
            }
        )
