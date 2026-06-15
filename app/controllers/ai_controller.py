import json

from datetime import date

from flask import current_app, render_template
from flask_login import current_user, login_required

from app.utils.anomaly import build_anomaly_page_context
from app.utils.forecast import build_forecast_page_context, build_prediction_page_context, get_prediction_cache, get_prediction_summary, load_forecast


def insights():
    return render_template("ai/insights.html")


@login_required
def prediction():
    try:
        predictions = get_prediction_cache(current_user.id)
        actuals = load_forecast(current_user.id)
        summary = get_prediction_summary(current_user.id) if predictions else {}
        no_data = len(predictions) == 0

        predictions = [
            {**row, "target_date": str(row.get("target_date", ""))}
            for row in predictions
        ]
        actuals = [
            {**row, "date": str(row.get("date", ""))}
            for row in actuals
        ]

        context = {
            "predictions": predictions,
            "actuals": actuals,
            "summary": summary,
            "today": date.today().isoformat(),
            "no_data": no_data,
            "actuals_json": json.dumps(actuals, default=str),
            "predictions_json": json.dumps(predictions, default=str),
            "chart_actuals": [],
            "chart_predictions": [],
            "chart_prediction_upper": [],
            "chart_prediction_lower": [],
            "category_chart": {key: [] for key in ("transport", "electricity", "food", "other")},
            "chart_today": date.today().isoformat(),
            "chart_min": "",
            "chart_max": "",
            "no_data_message": "Run the forecast notebook first or wait for the scheduler to generate predictions",
            **summary,
        }
    except Exception:
        current_app.logger.exception("Prediction page context failed; falling back to empty state")
        context = {
            "actuals": [],
            "predictions": [],
            "actuals_json": "[]",
            "predictions_json": "[]",
            "chart_actuals": [],
            "chart_predictions": [],
            "chart_prediction_upper": [],
            "chart_prediction_lower": [],
            "category_chart": {key: [] for key in ("transport", "electricity", "food", "other")},
            "today": "",
            "chart_today": "",
            "chart_min": "",
            "chart_max": "",
            "next_30_avg": 0.0,
            "next_90_avg": 0.0,
            "next_180_avg": 0.0,
            "predicted_avg": 0.0,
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
            "no_data": True,
        }
    try:
        return render_template("ai/prediction.html", **context)
    except Exception:
        current_app.logger.exception("Prediction template render failed; falling back to empty state")
        return render_template(
            "ai/prediction.html",
            actuals=[],
            predictions=[],
            actuals_json="[]",
            predictions_json="[]",
            chart_actuals=[],
            chart_predictions=[],
            chart_prediction_upper=[],
            chart_prediction_lower=[],
            category_chart={key: [] for key in ("transport", "electricity", "food", "other")},
            today="",
            chart_today="",
            chart_min="",
            chart_max="",
            next_30_avg=0.0,
            next_90_avg=0.0,
            next_180_avg=0.0,
            predicted_avg=0.0,
            trend_pct=0.0,
            trend_direction="down",
            annual_projection=0.0,
            vs_global_avg_pct=0.0,
            vs_global_direction="below",
            peak_day=None,
            peak_kg=0.0,
            lowest_day=None,
            lowest_kg=0.0,
            days_above_global=0,
            days_below_global=0,
            category_breakdown={key: 0.0 for key in ("transport", "electricity", "food", "other")},
            best_category="transport",
            worst_category="transport",
            no_data=True,
            no_data_message="Run the forecast notebook first or wait for the scheduler to generate predictions",
        )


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
            },
            "anomaly_summary": {
                "total": 0,
                "high_count": 0,
                "medium_count": 0,
                "last_detected": None,
            },
        }
    return render_template("ai/anomaly.html", **context)
