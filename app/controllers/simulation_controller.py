from __future__ import annotations

from flask import jsonify, render_template, request
from flask_login import current_user

from app.utils.db_queries import (
    get_baseline_emissions,
    get_current_sustainability_score,
    get_emission_factors,
)
from app.utils.simulator_service import calculate_scenario


def _current_user_id() -> int:
    return int(current_user.id)


def _legacy_base_data(baseline: dict[str, object]) -> dict[str, object]:
    return {
        "log_date": baseline.get("log_date"),
        "transport": baseline.get("transport_kg", 0),
        "electricity": baseline.get("electricity_kg", 0),
        "food": baseline.get("food_kg", 0),
        "other": baseline.get("other_kg", 0),
        "total": baseline.get("total_kg", 0),
        "source_table": baseline.get("source_table"),
    }


def _baseline_with_goal(baseline: dict[str, object], score_info: dict[str, object]) -> dict[str, object]:
    baseline_copy = dict(baseline)
    baseline_copy["daily_goal_kg"] = score_info.get("daily_goal_kg", baseline_copy.get("goal_kg", 10))
    return baseline_copy


def simulator():
    user_id = _current_user_id()
    baseline = get_baseline_emissions(user_id)
    factors = get_emission_factors()
    score_info = get_current_sustainability_score(user_id)
    baseline_for_simulator = _baseline_with_goal(baseline, score_info)

    return render_template(
        "simulation/simulator.html",
        baseline=baseline_for_simulator,
        factors=factors,
        current_score=score_info.get("score", 0),
        current_score_info=score_info,
        diet_options=factors.get("diet_options", []),
    )


def simulate_habit_changes():
    user_id = _current_user_id()
    baseline = get_baseline_emissions(user_id)
    score_info = get_current_sustainability_score(user_id)
    return render_template(
        "simulate.html",
        base_data=_legacy_base_data(baseline),
        current_score=score_info.get("score", 0),
    )


def goals():
    return render_template("simulation/goals.html")


def simulate_api():
    payload = request.get_json(silent=True) or {}

    try:
        car_pct = int(payload.get("car_pct"))
        diet_type = int(payload.get("diet_type"))
        electricity_pct = int(payload.get("electricity_pct"))
        transit_days = int(payload.get("transit_days"))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid simulator inputs."}), 400

    if not (0 <= car_pct <= 100 and 0 <= diet_type <= 3 and 0 <= electricity_pct <= 100 and 0 <= transit_days <= 7):
        return jsonify({"error": "Simulator inputs are out of range."}), 400

    user_id = _current_user_id()
    baseline = get_baseline_emissions(user_id)
    score_info = get_current_sustainability_score(user_id)
    factors = get_emission_factors()
    result = calculate_scenario(
        baseline=_baseline_with_goal(baseline, score_info),
        factors=factors,
        inputs={
            "car_pct": car_pct,
            "diet_type": diet_type,
            "electricity_pct": electricity_pct,
            "transit_days": transit_days,
        },
    )
    return jsonify(result)
