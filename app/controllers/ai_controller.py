import json

from flask import current_app, render_template
from flask_login import current_user, login_required

from app.utils.forecast import build_forecast_page_context


def insights():
    return render_template("ai/insights.html")


def prediction():
    return render_template("ai/prediction.html")


@login_required
def forecast():
    try:
        context = build_forecast_page_context(int(current_user.id))
    except Exception:
        current_app.logger.exception("Forecast page context failed; falling back to empty state")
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
            "today": "",
            "no_data": True,
        }
    try:
        context["actuals_json"] = json.dumps(context.get("actuals", []), default=str)
        context["predictions_json"] = json.dumps(context.get("predictions", []), default=str)
        return render_template("ai/forecast.html", **context)
    except Exception:
        current_app.logger.exception("Forecast template render failed; falling back to empty state")
        return render_template(
            "ai/forecast.html",
            actuals=[],
            predictions=[],
            predicted_avg=0.0,
            trend_pct=0.0,
            trend_direction="down",
            annual_projection=0.0,
            vs_global_avg_pct=0.0,
            vs_global_direction="below",
            vs_global_delta=0.0,
            actuals_json="[]",
            predictions_json="[]",
            today="",
            no_data=True,
        )


def recommendations():
    return render_template("ai/recommendations.html")


def anomaly():
    return render_template("ai/anomaly.html")
