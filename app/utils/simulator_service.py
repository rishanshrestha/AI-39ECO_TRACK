"""Pure simulation logic for the Scenario Simulator."""
from __future__ import annotations

import logging
from typing import Any


DIET_KEYS = ("meat_heavy", "omnivore", "vegetarian", "vegan")
logger = logging.getLogger(__name__)


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


def _round(value: float, places: int = 2) -> float:
    return round(float(value or 0), places)


def _normalize_baseline(baseline: dict[str, Any]) -> dict[str, float]:
    def _required_float(key: str) -> float:
        if key not in baseline:
            logger.warning("Simulator baseline missing category key: %s", key)
            return 0.0
        value = baseline.get(key)
        try:
            return float(value or 0)
        except (TypeError, ValueError):
            logger.warning("Simulator baseline category %s is not numeric: %r", key, value)
            return 0.0

    transport = _required_float("transport_kg")
    electricity = _required_float("electricity_kg")
    food = _required_float("food_kg")
    other = _required_float("other_kg")
    try:
        total = float(baseline.get("total_kg") or (transport + electricity + food + other))
    except (TypeError, ValueError):
        logger.warning("Simulator baseline total_kg is not numeric: %r", baseline.get("total_kg"))
        total = transport + electricity + food + other
    if total <= 0:
        total = transport + electricity + food + other
    if other <= 0 and total > 0:
        other = max(0.0, total - transport - electricity - food)
    return {
        "transport_kg": max(0.0, transport),
        "electricity_kg": max(0.0, electricity),
        "food_kg": max(0.0, food),
        "other_kg": max(0.0, other),
        "total_kg": max(0.0, total),
        "daily_goal_kg": float(baseline.get("daily_goal_kg") or baseline.get("goal_kg") or 10.0),
    }


def _diet_profile(factors: dict[str, Any], diet_type: int) -> dict[str, Any]:
    diet_profiles = factors.get("diet_profiles") or {}
    profile = diet_profiles.get(int(diet_type))
    if profile:
        return profile
    index = int(diet_type)
    return {
        "id": index,
        "key": DIET_KEYS[index] if 0 <= index < len(DIET_KEYS) else "omnivore",
        "label": "Omnivore",
        "reduction_pct": 20.0,
    }


def calculate_score(total_kg: float, daily_goal_kg: float) -> float:
    """Convert emissions into a sustainability score on a 0-100 scale.

    Lower emissions yield a higher score. The score moves by 20 points when
    emissions equal one daily goal, so the goal acts as the calibration point.
    """
    goal = float(daily_goal_kg or 0) or 10.0
    score = 100.0 - ((float(total_kg or 0) / goal) * 20.0)
    return round(_clamp(score, 0.0, 100.0), 1)


def calculate_scenario(
    baseline: dict[str, Any],
    factors: dict[str, Any],
    inputs: dict[str, Any],
) -> dict[str, Any]:
    """Return the full simulator response as a plain dictionary."""
    normalized = _normalize_baseline(baseline)

    current_by_category = {
        "transport": _round(normalized["transport_kg"], 2),
        "electricity": _round(normalized["electricity_kg"], 2),
        "food": _round(normalized["food_kg"], 2),
        "other": _round(normalized["other_kg"], 2),
    }
    current_total = _round(sum(current_by_category.values()), 2)

    car_pct = _clamp(float(inputs.get("car_pct", 0)), 0.0, 100.0)
    diet_type = int(_clamp(float(inputs.get("diet_type", 0)), 0.0, 3.0))
    electricity_pct = _clamp(float(inputs.get("electricity_pct", 0)), 0.0, 100.0)
    transit_days = _clamp(float(inputs.get("transit_days", 0)), 0.0, 7.0)

    transport_car_efficiency = float(factors.get("transport_car_use_reduction_pct_per_slider_pct") or 0.75)
    transit_day_efficiency = float(factors.get("transport_transit_day_reduction_pct") or 5.0)
    electricity_green_efficiency = float(
        factors.get("electricity_green_mix_reduction_pct_per_slider_pct") or 0.80
    )
    diet_profile = _diet_profile(factors, diet_type)
    diet_reduction_pct = _clamp(float(diet_profile.get("reduction_pct") or 0), 0.0, 100.0)

    transport_reduction_pct = _clamp(
        (car_pct * transport_car_efficiency) + (transit_days * transit_day_efficiency),
        0.0,
        100.0,
    )
    electricity_reduction_pct = _clamp(electricity_pct * electricity_green_efficiency, 0.0, 100.0)

    projected_transport = max(
        0.0,
        normalized["transport_kg"] * (1.0 - (transport_reduction_pct / 100.0)),
    )
    projected_electricity = max(
        0.0,
        normalized["electricity_kg"] * (1.0 - (electricity_reduction_pct / 100.0)),
    )
    projected_food = max(
        0.0,
        normalized["food_kg"] * (1.0 - (diet_reduction_pct / 100.0)),
    )
    projected_other = max(0.0, normalized["other_kg"])

    projected_by_category = {
        "transport": _round(projected_transport, 2),
        "electricity": _round(projected_electricity, 2),
        "food": _round(projected_food, 2),
        "other": _round(projected_other, 2),
    }
    projected_total = _round(sum(projected_by_category.values()), 2)

    co2_saved_per_day = _round(max(0.0, current_total - projected_total), 2)
    co2_saved_per_month = _round(co2_saved_per_day * 30.0, 2)

    trees_absorbed_per_year = float(factors.get("trees_absorbed_per_year") or 21.0)
    trees_saved = 0.0
    if trees_absorbed_per_year > 0:
        trees_saved = (co2_saved_per_day * 365.0) / trees_absorbed_per_year

    car_co2_per_km = float(factors.get("car_co2_per_km") or 0.192)
    fuel_cost_per_km = float(factors.get("fuel_cost_per_km") or 0.12)
    transport_savings = max(0.0, current_by_category["transport"] - projected_by_category["transport"])
    fuel_cost_saved = 0.0
    if car_co2_per_km > 0:
        fuel_cost_saved = (transport_savings / car_co2_per_km) * fuel_cost_per_km

    daily_goal = float(normalized["daily_goal_kg"] or 10.0)
    current_score = calculate_score(current_total, daily_goal)
    projected_score = calculate_score(projected_total, daily_goal)
    score_delta = round(projected_score - current_score, 1)
    score_delta_label = f"+{score_delta:.0f} pts" if score_delta >= 0 else f"{score_delta:.0f} pts"

    delta_pct = 0.0
    if current_total > 0:
        delta_pct = ((projected_total - current_total) / current_total) * 100.0

    return {
        "current_co2_per_day": _round(current_total, 2),
        "projected_co2_per_day": _round(projected_total, 2),
        "co2_saved_per_day": _round(co2_saved_per_day, 2),
        "co2_saved_per_month": _round(co2_saved_per_month, 2),
        "savings_co2": _round(co2_saved_per_day, 2),
        "trees_saved": _round(trees_saved, 2),
        "fuel_cost_saved": _round(fuel_cost_saved, 2),
        "current_by_category": current_by_category,
        "projected_by_category": projected_by_category,
        "current_total": _round(current_total, 2),
        "projected_total": _round(projected_total, 2),
        "current_score": current_score,
        "projected_score": projected_score,
        "score_delta": _round(score_delta, 1),
        "score_delta_label": score_delta_label,
        "projected_delta_pct": _round(delta_pct, 1),
        "slider_state": {
            "car_pct": int(round(car_pct)),
            "diet_type": diet_type,
            "electricity_pct": int(round(electricity_pct)),
            "transit_days": int(round(transit_days)),
        },
        "diet_label": diet_profile.get("label", "Omnivore"),
    }
