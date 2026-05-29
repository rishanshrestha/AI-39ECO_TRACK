"""Meal logging controller."""
from __future__ import annotations

from datetime import date
import json

from flask import flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.models import meal_model

FOOD_ORDER = [
    "white_rice",
    "beef",
    "chicken",
    "eggs",
    "milk",
    "bread",
    "lentils",
    "tofu",
    "fish_tuna",
    "potato",
    "cheese",
    "oats",
]


def log_meal_page():
    foods = meal_model.fetch_foods()
    foods_by_id = {food["id"]: food for food in foods}
    ordered_foods = [foods_by_id[food_id] for food_id in FOOD_ORDER if food_id in foods_by_id]

    log_date = date.today()
    emission_log = meal_model.fetch_emission_log(current_user.id, log_date) or {}
    daily_total = 10.4
    if emission_log and emission_log.get("total_co2") is not None:
        daily_total = float(emission_log.get("total_co2") or 0.0)

    return render_template(
        "log_meal.html",
        foods=ordered_foods,
        log_date=log_date,
        daily_total=daily_total,
    )


def submit_meal_log():
    meal_type = (request.form.get("meal_type") or "").strip().lower()
    items_raw = request.form.get("items", "[]")

    if meal_type not in {"breakfast", "lunch", "dinner", "snack"}:
        flash("Please choose a meal type.", "error")
        return redirect(url_for("log.log_meal"))

    try:
        items = json.loads(items_raw)
    except json.JSONDecodeError:
        items = []

    if not isinstance(items, list):
        items = []

    food_ids = [item.get("food_id") for item in items if isinstance(item, dict)]
    factors = meal_model.fetch_food_factors(food_ids)

    normalized_items: list[dict[str, int]] = []
    total_meal_co2 = 0.0
    for item in items:
        if not isinstance(item, dict):
            continue
        food_id = (item.get("food_id") or "").strip()
        if not food_id or food_id not in factors:
            continue
        try:
            grams = int(item.get("grams", 0))
        except (TypeError, ValueError):
            grams = 0
        if grams <= 0:
            continue
        factor = factors[food_id]
        total_meal_co2 += grams * factor
        normalized_items.append({"food_id": food_id, "grams": grams})

    if not normalized_items:
        flash("Select at least one food item.", "error")
        return redirect(url_for("log.log_meal"))

    total_meal_co2 = round(total_meal_co2, 4)
    log_date = date.today()
    items_json = json.dumps(normalized_items, ensure_ascii=True)

    try:
        meal_model.insert_meal_log(current_user.id, log_date, meal_type, items_json, total_meal_co2)
        meal_model.upsert_emission_log(current_user.id, log_date, total_meal_co2)
        meal_model.commit()
    except Exception:
        meal_model.rollback()
        raise

    flash(f"Meal logged: {total_meal_co2:.3f} kg CO2 added", "success")
    return redirect(url_for("dashboard.dashboard"))
