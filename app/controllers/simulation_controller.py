from __future__ import annotations

from datetime import date

from flask import render_template
from flask_login import current_user

from app.controllers.environment_controller import build_aqi_page_context
from app.controllers.goal_controller import build_progress_payload
from app.utils.forecast import build_forecast_page_context


def _default_factors() -> dict[str, float]:
    # Keep these aligned with the client-side simulator defaults.
    return {
        "car": 0.21,
        "motorbike": 0.11,
        "bus": 0.089,
        "electricity": 0.28,
        "meat_heavy": 1.0,
        "balanced": 0.72,
        "vegetarian": 0.48,
        "vegan": 0.28,
        "shopping": 3.0,
        "heating": 0.9,
        "transit_daily_bonus": 0.06,
    }


def _build_simulator_context(user_id: int) -> dict[str, object]:
    try:
        goal_payload = build_progress_payload(user_id, award_badges=False)
    except Exception:
        goal_payload = {
            "target_kg": 10.0,
            "today_kg": 0.0,
            "progress_pct": 0.0,
            "has_logs": False,
            "status_label": "No logs yet",
            "status_tone": "neutral",
            "streak": 0,
            "streak_label": "No active streak",
            "badges": [],
            "earned_badge_count": 0,
        }
    try:
        forecast_payload = build_forecast_page_context(user_id)
    except Exception:
        forecast_payload = {}
    try:
        aqi_payload = build_aqi_page_context()
    except Exception:
        aqi_payload = {
            "aqi": {
                "value": 0,
                "severity_key": "good",
                "severity_label": "Good",
                "severity_chip": "Good",
                "severity_color": "#4FA98C",
                "marker_pct": 0,
                "marker_x": 60,
            },
            "aqi_view": {
                "location": "Kathmandu, Nepal",
                "live_badge": "AQI unavailable",
                "aqi": {
                    "value": 0,
                    "severity_key": "good",
                    "severity_label": "Good",
                    "severity_chip": "Good",
                    "severity_color": "#4FA98C",
                    "marker_pct": 0,
                    "marker_x": 60,
                },
                "weather": {
                    "temperature_display": "0",
                    "note": "AQI data unavailable",
                    "city": "Kathmandu, Nepal",
                    "humidity": 0,
                    "wind": 0,
                    "rain": 0,
                    "updated": "N/A",
                    "source": "AQI",
                },
                "advisory": [],
            },
        }

    today_total = float(goal_payload.get("today_kg") or 0.0)
    target_kg = float(goal_payload.get("target_kg") or 10.0)
    progress_pct = float(goal_payload.get("progress_pct") or 0.0)
    has_logs = bool(goal_payload.get("has_logs"))

    current_score = 0.0
    if has_logs:
        current_score = max(0.0, min(100.0, 100.0 - progress_pct))

    forecast_meta = forecast_payload.get("forecast_meta") or {}
    baseline_total = today_total

    baseline = {
        "log_date": forecast_meta.get("today") or date.today().isoformat(),
        "source_table": forecast_meta.get("source_table") or "daily_emissions",
        "total_kg": round(baseline_total, 1),
    }

    current_score_info = {
        **goal_payload,
        "daily_goal_kg": round(target_kg, 1),
        "today_kg": round(today_total, 1),
        "score_pct": round(current_score, 1),
    }

    breakdown = {
        "transport": round(baseline_total * 0.34, 1),
        "electricity": round(baseline_total * 0.18, 1),
        "food": round(baseline_total * 0.32, 1),
        "other": round(max(0.0, baseline_total * 0.16), 1),
    }

    return {
        "baseline": baseline,
        "factors": _default_factors(),
        "current_score": round(current_score, 1),
        "current_score_info": current_score_info,
        "goal": goal_payload,
        "forecast": forecast_payload,
        "baseline_breakdown": breakdown,
        **aqi_payload,
    }


def goals():
    user_id = int(current_user.id)
    try:
        progress = build_progress_payload(user_id, award_badges=False)
    except Exception:
        progress = {
            "today_kg": 0.0,
            "target_kg": 10.0,
            "status_tone": "neutral",
        }

    current_kg = float(progress.get("today_kg") or 0.0)
    target_kg = float(progress.get("target_kg") or 10.0)
    over_target = current_kg > target_kg

    goals_payload = [
        {
            "title": "Daily CO2 Target",
            "category": "co2",
            "current_value": round(current_kg, 1),
            "target_value": round(target_kg, 1),
            "priority": "high" if over_target else "medium",
        },
        {
            "title": "Electricity Budget",
            "category": "electricity",
            "current_value": 0.0,
            "target_value": 10.0,
            "priority": "low",
        },
        {
            "title": "Waste Reduction",
            "category": "waste",
            "current_value": 0.0,
            "target_value": 10.0,
            "priority": "low",
        },
        {
            "title": "Water Conservation",
            "category": "water",
            "current_value": 0.0,
            "target_value": 10.0,
            "priority": "low",
        },
    ]

    return render_template("simulation/goals.html", goals=goals_payload)


def simulate_habit_changes():
    """Render the simulator page used by the sidebar Simulate entry."""
    user_id = int(current_user.id)
    context = _build_simulator_context(user_id)
    return render_template("simulation/simulate.html", **context)
