"""Meal logging routes."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from flask import Blueprint, jsonify, render_template, request
from flask_login import current_user, login_required
from pymysql.err import OperationalError, ProgrammingError

from app.controllers import alerts_controller
from app.controllers.dashboard_controller import _fetch_sustainability_score
from app.extensions import csrf, mysql
from app.models.meal import FoodItem, get_today_emission_total
from app.models.monthly_trends import refresh_monthly_summary
from app.utils.eco_tips_service import invalidate_tips_cache


food_bp = Blueprint("food", __name__, url_prefix="/food")
DAILY_BUDGET_KG = Decimal("9.8")
MEAL_TYPES = {"Breakfast", "Lunch", "Dinner", "Snack"}
IMPACT_CATEGORIES = ("plants", "dairy", "meat", "fish")


def _impact_category(name: str, base_category: str) -> str:
    label = (name or "").lower()
    if "fish" in label:
        return "fish"

    dairy_keywords = ("milk", "yogurt", "dahi", "cheese", "paneer", "ghee", "ice cream")
    if any(keyword in label for keyword in dairy_keywords):
        return "dairy"

    if base_category != "animal":
        return "plants"

    return "meat"


def _decimal(value, default: str = "0") -> Decimal:
    try:
        return Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return Decimal(default)


def _table_columns(table_name: str) -> set[str]:
    cursor = mysql.connection.cursor()
    try:
        cursor.execute(f"SHOW COLUMNS FROM {table_name}")
        return {str(row["Field"]).lower() for row in (cursor.fetchall() or [])}
    finally:
        cursor.close()


def _add_today_food_emissions(cursor, user_id: int | str, total_co2: Decimal) -> None:
    columns = _table_columns("emission_logs")
    insert_columns = ["user_id"]
    insert_values = ["%s"]
    params: list = [user_id]
    update_parts = []

    if "log_date" in columns:
        insert_columns.append("log_date")
        insert_values.append("CURDATE()")
    elif "date" in columns:
        insert_columns.append("date")
        insert_values.append("CURDATE()")

    for column in ("food_kg", "food_co2", "total_co2"):
        if column not in columns:
            continue
        insert_columns.append(column)
        insert_values.append("%s")
        params.append(total_co2)
        update_parts.append(f"{column} = {column} + VALUES({column})")

    if not update_parts:
        return

    statement = f"""
        INSERT INTO emission_logs ({", ".join(insert_columns)})
        VALUES ({", ".join(insert_values)})
        ON DUPLICATE KEY UPDATE {", ".join(update_parts)}
        """
    try:
        cursor.execute(statement, tuple(params))
    except OperationalError as exc:
        if not (exc.args and exc.args[0] == 1364 and "date" in str(exc).lower()):
            raise
        if "date" in insert_columns:
            raise
        retry_columns = insert_columns + ["date"]
        retry_values = insert_values + ["CURDATE()"]
        retry_statement = f"""
            INSERT INTO emission_logs ({", ".join(retry_columns)})
            VALUES ({", ".join(retry_values)})
            ON DUPLICATE KEY UPDATE {", ".join(update_parts)}
            """
        cursor.execute(retry_statement, tuple(params))


@food_bp.get("/log")
@login_required
def log_meal():
    food_items = FoodItem.all()
    today_total_co2 = float(get_today_emission_total(current_user.id))
    return render_template(
        "footprint/log_meal.html",
        food_items=food_items,
        today_total_co2=today_total_co2,
        daily_budget=float(DAILY_BUDGET_KG),
    )


@food_bp.post("/log")
@csrf.exempt
@login_required
def save_meal():
    payload = request.get_json(silent=True) or {}
    meal_type = payload.get("meal_type")
    is_vegan = bool(payload.get("is_vegan"))
    items = payload.get("items") or []

    if meal_type not in MEAL_TYPES:
        return jsonify({"success": False, "error": "Choose a valid meal type."}), 400
    if not isinstance(items, list) or not items:
        return jsonify({"success": False, "error": "Select at least one food item."}), 400

    requested: dict[int, Decimal] = {}
    for item in items:
        food_item_id = int(item.get("food_item_id") or 0)
        grams = _decimal(item.get("grams"))
        if food_item_id <= 0 or grams <= 0:
            return jsonify({"success": False, "error": "Each item needs a positive gram amount."}), 400
        requested[food_item_id] = requested.get(food_item_id, Decimal("0")) + grams

    placeholders = ", ".join(["%s"] * len(requested))
    cursor = mysql.connection.cursor()
    try:
        cursor.execute(
            f"""
            SELECT id, name, emission_factor, category
            FROM food_items
            WHERE id IN ({placeholders})
            """,
            tuple(requested.keys()),
        )
        foods = {int(row["id"]): row for row in (cursor.fetchall() or [])}
        if len(foods) != len(requested):
            return jsonify({"success": False, "error": "One or more foods could not be found."}), 404
        if is_vegan and any(row["category"] == "animal" for row in foods.values()):
            return jsonify({"success": False, "error": "Vegan meals cannot include animal items."}), 400

        total_co2 = Decimal("0")
        line_items = []
        for food_item_id, grams in requested.items():
            factor = _decimal(foods[food_item_id]["emission_factor"])
            contribution = (grams * factor).quantize(Decimal("0.0001"))
            total_co2 += contribution
            food = foods[food_item_id]
            line_items.append(
                (
                    food_item_id,
                    food.get("name") or "",
                    grams,
                    contribution,
                    _impact_category(str(food.get("name") or ""), str(food.get("category") or "")),
                )
            )
        total_co2 = total_co2.quantize(Decimal("0.0001"))

        cursor.execute(
            """
            INSERT INTO meal_logs (user_id, meal_type, log_date, total_co2, is_vegan)
            VALUES (%s, %s, CURDATE(), %s, %s)
            """,
            (current_user.id, meal_type, total_co2, int(is_vegan)),
        )
        meal_log_id = cursor.lastrowid

        cursor.executemany(
            """
            INSERT INTO meal_log_items (
                meal_log_id,
                food_item_id,
                food_name,
                grams,
                co2_contribution,
                co2_value,
                category,
                meal_type,
                logged_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, NOW())
            """,
            [
                (
                    meal_log_id,
                    food_item_id,
                    food_name,
                    grams,
                    co2,
                    co2,
                    category,
                    meal_type,
                )
                for food_item_id, food_name, grams, co2, category in line_items
            ],
        )
        cursor.execute(
            """
            INSERT INTO user_activity (user_id, category, co2_kg, activity_date, notes)
            VALUES (%s, 'food', %s, CURDATE(), %s)
            """,
            (current_user.id, total_co2, f"{meal_type} meal log #{meal_log_id}"),
        )

        _add_today_food_emissions(cursor, current_user.id, total_co2)

        mysql.connection.commit()
    except Exception:
        mysql.connection.rollback()
        raise
    finally:
        cursor.close()

    today = date.today()
    try:
        refresh_monthly_summary(current_user.id, today.year, today.month)
    except ProgrammingError:
        pass

    try:
        alerts_controller.check_and_generate_alerts(current_user.id)
    except Exception:
        pass

    try:
        invalidate_tips_cache(current_user.id)
    except Exception:
        pass

    today_total = get_today_emission_total(current_user.id)
    sustainability_score = _fetch_sustainability_score(int(current_user.id))
    pct_of_daily = (total_co2 / DAILY_BUDGET_KG * Decimal("100")).quantize(Decimal("0.1"))
    return jsonify(
        {
            "success": True,
            "meal_log_id": meal_log_id,
            "total_co2": float(total_co2),
            "today_total_co2": float(today_total),
            "pct_of_daily": float(pct_of_daily),
            "sustainability_score": sustainability_score,
        }
    )


@food_bp.get("/history")
@login_required
def history():
    since = date.today() - timedelta(days=30)
    cursor = mysql.connection.cursor()
    try:
        cursor.execute(
            """
            SELECT id, meal_type, log_date, total_co2, is_vegan, created_at
            FROM meal_logs
            WHERE user_id = %s AND log_date >= %s
            ORDER BY log_date DESC, created_at DESC
            """,
            (current_user.id, since),
        )
        rows = cursor.fetchall() or []
    finally:
        cursor.close()

    return jsonify(
        [
            {
                "id": row["id"],
                "meal_type": row["meal_type"],
                "log_date": row["log_date"].isoformat(),
                "total_co2": float(row["total_co2"] or 0),
                "is_vegan": bool(row["is_vegan"]),
                "created_at": row["created_at"].isoformat() if row.get("created_at") else None,
            }
            for row in rows
        ]
    )


@food_bp.get("/summary")
@login_required
def summary():
    cursor = mysql.connection.cursor()
    try:
        cursor.execute(
            """
            SELECT
                COALESCE(ml.category, 'plants') AS category,
                SUM(COALESCE(ml.co2_value, ml.co2_contribution, 0)) AS total_co2
            FROM meal_log_items ml
            JOIN meal_logs m ON ml.meal_log_id = m.id
            WHERE m.user_id = %s AND m.log_date = CURDATE()
            GROUP BY COALESCE(ml.category, 'plants')
            """,
            (current_user.id,),
        )
        rows = cursor.fetchall() or []
    finally:
        cursor.close()

    totals = {category: 0.0 for category in IMPACT_CATEGORIES}
    for row in rows:
        category = str(row.get("category") or "plants")
        if category not in totals:
            continue
        totals[category] = float(row.get("total_co2") or 0)

    total_co2 = sum(totals.values())
    pct_of_daily = 0.0
    if total_co2 > 0:
        pct_of_daily = float((Decimal(str(total_co2)) / DAILY_BUDGET_KG * Decimal("100")).quantize(Decimal("0.1")))

    return jsonify(
        {
            "totals": totals,
            "total_co2": total_co2,
            "daily_budget": float(DAILY_BUDGET_KG),
            "pct_of_daily": pct_of_daily,
        }
    )
