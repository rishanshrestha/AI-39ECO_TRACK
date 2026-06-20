import json

from datetime import date

from flask import current_app, render_template
from flask_login import current_user, login_required

from app.utils.anomaly import build_anomaly_page_context
from app.utils.forecast import build_forecast_page_context


def insights():
    return render_template("ai/insights.html")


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
            "chart_today": "",
            "chart_min": "",
            "chart_max": "",
            "chart_actuals": [],
            "chart_predictions": [],
            "chart_prediction_upper": [],
            "chart_prediction_lower": [],
            "chart_y_min": 0.0,
            "chart_y_max": 1.0,
            "history_window_days": 45,
            "forecast_meta": {},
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
            chart_today="",
            chart_min="",
            chart_max="",
            chart_actuals=[],
            chart_predictions=[],
            chart_prediction_upper=[],
            chart_prediction_lower=[],
            chart_y_min=0.0,
            chart_y_max=1.0,
            history_window_days=45,
            forecast_meta={},
            no_data=True,
        )


def recommendations():
    return render_template("ai/recommendations.html")


@login_required
def anomaly():
    try:
        context = build_anomaly_page_context(int(current_user.id))
    except Exception:
        current_app.logger.exception("Anomaly page context failed; falling back to empty state")
        context = {
            "today": date.today().isoformat(),
            "no_data": True,
            "days_needed": 7,
            "source_label": "Live source tables",
            "anomaly_data": {
                "status": "insufficient_data",
                "min_days": 7,
                "current_days": 0,
                "anomaly_count": 0,
                "anomalies": [],
                "mean_kg": 0.0,
                "std_kg": 0.0,
                "upper_threshold": 0.0,
                "lower_threshold": 0.0,
                "chart_data": [],
                "source_label": "Live source tables",
            },
            "anomaly_summary": {
                "total": 0,
                "high_count": 0,
                "medium_count": 0,
                "last_detected": None,
            },
        }
    return render_template("ai/anomaly.html", **context)
