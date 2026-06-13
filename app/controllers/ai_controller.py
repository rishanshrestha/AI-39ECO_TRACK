import json

from flask import current_app, render_template
from flask_login import current_user, login_required

from app.utils.forecast import build_forecast_page_context, build_prediction_page_context, get_prediction_summary


def insights():
    return render_template("ai/insights.html")


@login_required
def prediction():
    try:
        context = build_prediction_page_context(int(current_user.id))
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
        context["actuals_json"] = json.dumps(context.get("actuals", []), default=str)
        context["predictions_json"] = json.dumps(context.get("predictions", []), default=str)
        actuals = context.get("actuals", []) or []
        predictions = context.get("predictions", []) or []
        chart_actuals = context.get("chart_actuals", []) or []
        meta = context.get("forecast_meta", {}) or {}
        current_app.logger.info(
            "Prediction debug before render | user=%s | today=%s | anchor=%s | window=%s..%s | source=%s | actual_len=%s | chart_actual_len=%s | actual_first3=%s | actual_last3=%s | chart_actual_first3=%s | chart_actual_last3=%s | prediction_len=%s | prediction_first3=%s | prediction_last3=%s",
            getattr(current_user, "id", None),
            meta.get("today") or context.get("today"),
            meta.get("query_anchor_date"),
            meta.get("query_window_start") or context.get("chart_min"),
            meta.get("query_window_end") or context.get("chart_max"),
            meta.get("source_table"),
            len(actuals),
            len(chart_actuals),
            actuals[:3],
            actuals[-3:] if actuals else [],
            chart_actuals[:3],
            chart_actuals[-3:] if chart_actuals else [],
            len(predictions),
            predictions[:3],
            predictions[-3:] if predictions else [],
        )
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
        actuals = context.get("actuals", []) or []
        predictions = context.get("predictions", []) or []
        chart_actuals = context.get("chart_actuals", []) or []
        meta = context.get("forecast_meta", {}) or {}
        current_app.logger.info(
            "Forecast debug before render | user=%s | today=%s | anchor=%s | window=%s..%s | source=%s | actual_len=%s | chart_actual_len=%s | actual_first3=%s | actual_last3=%s | chart_actual_first3=%s | chart_actual_last3=%s | forecast_len=%s | forecast_first3=%s | forecast_last3=%s",
            getattr(current_user, "id", None),
            meta.get("today") or context.get("today"),
            meta.get("query_anchor_date"),
            meta.get("query_window_start") or context.get("chart_min"),
            meta.get("query_window_end") or context.get("chart_max"),
            meta.get("source_table"),
            len(actuals),
            len(chart_actuals),
            actuals[:3],
            actuals[-3:] if actuals else [],
            chart_actuals[:3],
            chart_actuals[-3:] if chart_actuals else [],
            len(predictions),
            predictions[:3],
            predictions[-3:] if predictions else [],
        )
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


def anomaly():
    return render_template("ai/anomaly.html")
