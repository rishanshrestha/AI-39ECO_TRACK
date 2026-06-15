from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta

from flask import Blueprint, current_app, render_template
from flask_login import current_user, login_required

from app.extensions import mysql

carbon_overview_bp = Blueprint("carbon_overview", __name__, url_prefix="/footprint")

DEFAULT_MONTHLY_GOAL_KG = 270.0

CATEGORY_META = {
    "transport": {"label": "Transport", "icon": "commute", "color": "#22c55e"},
    "electricity": {"label": "Electricity", "icon": "bolt", "color": "#38bdf8"},
    "food": {"label": "Food", "icon": "restaurant", "color": "#f59e0b"},
    "other": {"label": "Other", "icon": "category", "color": "#ef4444"},
}


def _has_table(cursor, table_name: str) -> bool:
    cursor.execute("SHOW TABLES LIKE %s", (table_name,))
    return cursor.fetchone() is not None


def _columns(cursor, table_name: str) -> set[str]:
    if not _has_table(cursor, table_name):
        return set()
    cursor.execute(f"SHOW COLUMNS FROM `{table_name}`")
    return {str(row["Field"]).lower() for row in (cursor.fetchall() or [])}


def _pick(columns: set[str], options: list[str]) -> str | None:
    for option in options:
        if option.lower() in columns:
            return option
    return None


def _month_start(year: int, month: int) -> date:
    return date(year, month, 1)


def _next_month_start(year: int, month: int) -> date:
    if month == 12:
        return date(year + 1, 1, 1)
    return date(year, month + 1, 1)


def _previous_month(year: int, month: int) -> tuple[int, int]:
    if month == 1:
        return year - 1, 12
    return year, month - 1


def _first_row_value(row):
    if isinstance(row, dict):
        return next(iter(row.values()), 0)
    if row:
        return row[0]
    return 0


def _scalar(cursor, query: str, params: tuple) -> float:
    cursor.execute(query, params)
    try:
        return float(_first_row_value(cursor.fetchone()) or 0)
    except (TypeError, ValueError):
        return 0.0


def _sum_range(cursor, table: str, amount_col: str, date_col: str, user_id: int, start: date, end: date, extra_where: str = "") -> float:
    if not table or not amount_col or not date_col:
        return 0.0
    sql = (
        f"SELECT COALESCE(SUM(`{amount_col}`), 0) "
        f"FROM `{table}` "
        f"WHERE user_id = %s AND DATE(`{date_col}`) >= %s AND DATE(`{date_col}`) < %s"
    )
    if extra_where:
        sql += f" AND {extra_where}"
    return _scalar(cursor, sql, (user_id, start, end))


def _daily_range(cursor, table: str, amount_col: str, date_col: str, user_id: int, start: date, end: date, extra_where: str = "") -> dict[date, float]:
    if not table or not amount_col or not date_col:
        return {}
    sql = (
        f"SELECT DATE(`{date_col}`) AS day_key, COALESCE(SUM(`{amount_col}`), 0) AS total "
        f"FROM `{table}` "
        f"WHERE user_id = %s AND DATE(`{date_col}`) >= %s AND DATE(`{date_col}`) < %s"
    )
    if extra_where:
        sql += f" AND {extra_where}"
    sql += f" GROUP BY DATE(`{date_col}`)"
    cursor.execute(sql, (user_id, start, end))
    output: dict[date, float] = {}
    for row in cursor.fetchall() or []:
        key = row.get("day_key")
        if isinstance(key, datetime):
            key = key.date()
        if isinstance(key, date):
            output[key] = float(row.get("total") or 0)
    return output


def _monthly_summary(cursor, user_id: int, year: int, month: int, goal_kg: float) -> dict:
    start = _month_start(year, month)
    end = _next_month_start(year, month)

    transport_cols = _columns(cursor, "transport_logs")
    electricity_cols = _columns(cursor, "electricity_logs")
    meal_cols = _columns(cursor, "meal_logs")
    emission_cols = _columns(cursor, "emission_logs")
    activity_cols = _columns(cursor, "user_activity")

    transport_date = _pick(transport_cols, ["date", "created_at"])
    electricity_date = _pick(electricity_cols, ["logged_at", "created_at"])
    meal_date = _pick(meal_cols, ["log_date", "created_at"])
    emission_date = _pick(emission_cols, ["log_date", "date", "created_at"])
    activity_date = _pick(activity_cols, ["activity_date", "created_at"])

    transport_kg = _sum_range(cursor, "transport_logs", "co2_kg", transport_date or "", user_id, start, end)
    electricity_kg = _sum_range(cursor, "electricity_logs", "co2_kg", electricity_date or "", user_id, start, end)
    food_kg = _sum_range(cursor, "meal_logs", "total_co2", meal_date or "", user_id, start, end)

    other_kg = 0.0
    other_amount = _pick(emission_cols, ["other_kg", "other_co2", "other", "co2_kg"])
    if emission_date and other_amount:
        other_kg = _sum_range(cursor, "emission_logs", other_amount, emission_date, user_id, start, end)
    elif activity_date:
        other_kg = _sum_range(
            cursor,
            "user_activity",
            "co2_kg",
            activity_date,
            user_id,
            start,
            end,
            "LOWER(category) NOT IN ('transport', 'electricity', 'food')",
        )

    total_kg = transport_kg + electricity_kg + food_kg + other_kg
    goal_delta = total_kg - goal_kg

    return {
        "year": year,
        "month": month,
        "month_label": start.strftime("%b %Y"),
        "transport_kg": round(transport_kg, 1),
        "electricity_kg": round(electricity_kg, 1),
        "food_kg": round(food_kg, 1),
        "other_kg": round(other_kg, 1),
        "total_kg": round(total_kg, 1),
        "goal_kg": round(goal_kg, 1),
        "vs_goal": "On target" if goal_delta == 0 else f"{'↑' if goal_delta > 0 else '↓'} {abs(goal_delta):.1f} kg",
        "vs_goal_class": "over" if goal_delta > 0 else "under",
    }


def _build_last_six_months(cursor, user_id: int, goal_kg: float) -> list[dict]:
    today = date.today()
    year, month = today.year, today.month
    months: list[tuple[int, int]] = []
    for _ in range(6):
        months.append((year, month))
        year, month = _previous_month(year, month)
    months.reverse()
    return [_monthly_summary(cursor, user_id, y, m, goal_kg) for y, m in months]


def _daily_series(cursor, user_id: int) -> dict[str, list]:
    today = date.today()
    start = _month_start(today.year, today.month)
    end = today + timedelta(days=1)
    day_keys = [start + timedelta(days=i) for i in range((today - start).days + 1)]

    transport_cols = _columns(cursor, "transport_logs")
    electricity_cols = _columns(cursor, "electricity_logs")
    meal_cols = _columns(cursor, "meal_logs")
    emission_cols = _columns(cursor, "emission_logs")
    activity_cols = _columns(cursor, "user_activity")

    transport_date = _pick(transport_cols, ["date", "created_at"])
    electricity_date = _pick(electricity_cols, ["logged_at", "created_at"])
    meal_date = _pick(meal_cols, ["log_date", "created_at"])
    emission_date = _pick(emission_cols, ["log_date", "date", "created_at"])
    activity_date = _pick(activity_cols, ["activity_date", "created_at"])

    transport = _daily_range(cursor, "transport_logs", "co2_kg", transport_date or "", user_id, start, end)
    electricity = _daily_range(cursor, "electricity_logs", "co2_kg", electricity_date or "", user_id, start, end)
    food = _daily_range(cursor, "meal_logs", "total_co2", meal_date or "", user_id, start, end)
    other: dict[date, float] = defaultdict(float)
    other_amount = _pick(emission_cols, ["other_kg", "other_co2", "other", "co2_kg"])
    if emission_date and other_amount:
        for day, total in _daily_range(cursor, "emission_logs", other_amount, emission_date, user_id, start, end).items():
            other[day] += total
    elif activity_date:
        for day, total in _daily_range(
            cursor,
            "user_activity",
            "co2_kg",
            activity_date,
            user_id,
            start,
            end,
            "LOWER(category) NOT IN ('transport', 'electricity', 'food')",
        ).items():
            other[day] += total

    return {
        "labels": [str(day.day) for day in day_keys],
        "transport": [round(transport.get(day, 0.0), 2) for day in day_keys],
        "electricity": [round(electricity.get(day, 0.0), 2) for day in day_keys],
        "food": [round(food.get(day, 0.0), 2) for day in day_keys],
        "other": [round(other.get(day, 0.0), 2) for day in day_keys],
    }


def _monthly_goal(cursor, user_id: int) -> float:
    columns = _columns(cursor, "user_preferences")
    goal_col = _pick(columns, ["monthly_goal_kg", "goal_kg", "monthly_goal", "goal"])
    if not goal_col:
        return DEFAULT_MONTHLY_GOAL_KG
    try:
        cursor.execute(
            f"SELECT COALESCE(`{goal_col}`, %s) AS goal_kg FROM `user_preferences` WHERE user_id = %s LIMIT 1",
            (DEFAULT_MONTHLY_GOAL_KG, user_id),
        )
        return float(_first_row_value(cursor.fetchone()) or DEFAULT_MONTHLY_GOAL_KG)
    except Exception:
        return DEFAULT_MONTHLY_GOAL_KG


def _top_activities(cursor, user_id: int, start: date, end: date) -> list[dict]:
    rows: list[dict] = []

    if _has_table(cursor, "transport_logs"):
        cols = _columns(cursor, "transport_logs")
        date_col = _pick(cols, ["date", "created_at"])
        if date_col:
            cursor.execute(
                f"""
                SELECT
                    DATE(`{date_col}`) AS activity_date,
                    COALESCE(NULLIF(TRIM(notes), ''), CONCAT(COALESCE(origin, ''), ' → ', COALESCE(destination, '')), COALESCE(mode, 'Transport')) AS description,
                    co2_kg AS amount
                FROM transport_logs
                WHERE user_id = %s AND DATE(`{date_col}`) >= %s AND DATE(`{date_col}`) < %s
                ORDER BY co2_kg DESC, `{date_col}` DESC
                """,
                (user_id, start, end),
            )
            for row in cursor.fetchall() or []:
                rows.append({
                    "activity_date": row.get("activity_date"),
                    "description": row.get("description") or "Transport",
                    "amount": float(row.get("amount") or 0),
                    "icon": CATEGORY_META["transport"]["icon"],
                    "category_label": "Transport",
                })

    if _has_table(cursor, "electricity_logs"):
        cols = _columns(cursor, "electricity_logs")
        date_col = _pick(cols, ["logged_at", "created_at"])
        if date_col:
            cursor.execute(
                f"""
                SELECT DATE(`{date_col}`) AS activity_date, COALESCE(NULLIF(TRIM(appliance_name), ''), 'Electricity') AS description, co2_kg AS amount
                FROM electricity_logs
                WHERE user_id = %s AND DATE(`{date_col}`) >= %s AND DATE(`{date_col}`) < %s
                ORDER BY co2_kg DESC, `{date_col}` DESC
                """,
                (user_id, start, end),
            )
            for row in cursor.fetchall() or []:
                rows.append({
                    "activity_date": row.get("activity_date"),
                    "description": row.get("description") or "Electricity",
                    "amount": float(row.get("amount") or 0),
                    "icon": CATEGORY_META["electricity"]["icon"],
                    "category_label": "Electricity",
                })

    if _has_table(cursor, "meal_logs"):
        cols = _columns(cursor, "meal_logs")
        date_col = _pick(cols, ["log_date", "created_at"])
        if date_col:
            cursor.execute(
                f"""
                SELECT DATE(`{date_col}`) AS activity_date, meal_type, total_co2 AS amount
                FROM meal_logs
                WHERE user_id = %s AND DATE(`{date_col}`) >= %s AND DATE(`{date_col}`) < %s
                ORDER BY total_co2 DESC, `{date_col}` DESC
                """,
                (user_id, start, end),
            )
            for row in cursor.fetchall() or []:
                rows.append({
                    "activity_date": row.get("activity_date"),
                    "description": row.get("meal_type") or "Meal",
                    "amount": float(row.get("amount") or 0),
                    "icon": CATEGORY_META["food"]["icon"],
                    "category_label": "Food",
                })

    if _has_table(cursor, "emission_logs"):
        cols = _columns(cursor, "emission_logs")
        date_col = _pick(cols, ["log_date", "date", "created_at"])
        amount_col = _pick(cols, ["other_kg", "other_co2", "co2_kg"])
        if date_col and amount_col:
            desc_col = _pick(cols, ["category", "source", "type", "notes", "description"])
            desc_expr = f"COALESCE(NULLIF(TRIM(`{desc_col}`), ''), 'Other emissions')" if desc_col else "'Other emissions'"
            cursor.execute(
                f"""
                SELECT DATE(`{date_col}`) AS activity_date, {desc_expr} AS description, `{amount_col}` AS amount
                FROM emission_logs
                WHERE user_id = %s AND DATE(`{date_col}`) >= %s AND DATE(`{date_col}`) < %s
                ORDER BY `{amount_col}` DESC, `{date_col}` DESC
                """,
                (user_id, start, end),
            )
            for row in cursor.fetchall() or []:
                rows.append({
                    "activity_date": row.get("activity_date"),
                    "description": row.get("description") or "Other emissions",
                    "amount": float(row.get("amount") or 0),
                    "icon": CATEGORY_META["other"]["icon"],
                    "category_label": "Other",
                })

    if not rows and _has_table(cursor, "user_activity"):
        cols = _columns(cursor, "user_activity")
        date_col = _pick(cols, ["activity_date", "created_at"])
        if date_col:
            cursor.execute(
                f"""
                SELECT DATE(COALESCE(activity_date, `{date_col}`)) AS activity_date,
                       COALESCE(NULLIF(TRIM(notes), ''), category) AS description,
                       co2_kg AS amount,
                       category
                FROM user_activity
                WHERE user_id = %s
                  AND LOWER(category) NOT IN ('transport', 'electricity', 'food')
                  AND DATE(COALESCE(activity_date, `{date_col}`)) >= %s
                  AND DATE(COALESCE(activity_date, `{date_col}`)) < %s
                ORDER BY co2_kg DESC, COALESCE(activity_date, `{date_col}`) DESC
                """,
                (user_id, start, end),
            )
            for row in cursor.fetchall() or []:
                rows.append({
                    "activity_date": row.get("activity_date"),
                    "description": row.get("description") or "Other activity",
                    "amount": float(row.get("amount") or 0),
                    "icon": CATEGORY_META["other"]["icon"],
                    "category_label": "Other",
                })

    rows.sort(key=lambda item: float(item.get("amount") or 0), reverse=True)
    return rows[:5]


@carbon_overview_bp.get("/carbon-overview")
@login_required
def carbon_overview():
    today = date.today()
    user_id = current_user.id
    fallback_context = {
        "current_month_label": today.strftime("%B %Y"),
        "month_goal_kg": DEFAULT_MONTHLY_GOAL_KG,
        "total_kg": 0.0,
        "last_total_kg": 0.0,
        "vs_last_month_pct": 0.0,
        "vs_last_month_label": "No change",
        "vs_last_month_class": "neutral",
        "daily_average_kg": 0.0,
        "goal_progress_pct": 0.0,
        "goal_progress_width": 0.0,
        "month_goal_remaining": DEFAULT_MONTHLY_GOAL_KG,
        "current_month": {"year": today.year, "month": today.month},
        "month_series": [],
        "category_cards": [],
        "donut_categories": [
            {"label": CATEGORY_META[key]["label"], "kg": 0.0, "pct": 0.0, "color": CATEGORY_META[key]["color"]}
            for key in ("transport", "electricity", "food", "other")
        ],
        "top_activities": [],
        "monthly_goal_kg": DEFAULT_MONTHLY_GOAL_KG,
        "daily_chart_labels": [],
        "daily_chart_transport": [],
        "daily_chart_electricity": [],
        "daily_chart_food": [],
        "daily_chart_other": [],
        "page_error": None,
    }

    try:
        cursor = mysql.connection.cursor(dictionary=True)
        try:
            goal_kg = _monthly_goal(cursor, user_id)
            current_month = _monthly_summary(cursor, user_id, today.year, today.month, goal_kg)
            prev_year, prev_month = _previous_month(today.year, today.month)
            previous_month = _monthly_summary(cursor, user_id, prev_year, prev_month, goal_kg)
            month_series = _build_last_six_months(cursor, user_id, goal_kg)
            daily_series = _daily_series(cursor, user_id)

            total_kg = current_month["total_kg"]
            last_total_kg = previous_month["total_kg"]
            if last_total_kg > 0:
                vs_last_month_pct = round(((total_kg - last_total_kg) / last_total_kg) * 100, 1)
            elif total_kg > 0:
                vs_last_month_pct = 100.0
            else:
                vs_last_month_pct = 0.0

            if vs_last_month_pct > 0:
                vs_last_month_label = f"↑ {abs(vs_last_month_pct):.1f}%"
                vs_last_month_class = "negative"
            elif vs_last_month_pct < 0:
                vs_last_month_label = f"↓ {abs(vs_last_month_pct):.1f}%"
                vs_last_month_class = "positive"
            else:
                vs_last_month_label = "No change"
                vs_last_month_class = "neutral"

            days_elapsed = max(1, today.day)
            daily_average_kg = round(total_kg / days_elapsed, 2) if total_kg else 0.0
            goal_progress_pct = round((total_kg / goal_kg) * 100, 1) if goal_kg > 0 else 0.0
            goal_progress_width = min(goal_progress_pct, 100.0)
            month_goal_remaining = round(max(0.0, goal_kg - total_kg), 1)

            category_values = {
                "transport": current_month["transport_kg"],
                "electricity": current_month["electricity_kg"],
                "food": current_month["food_kg"],
                "other": current_month["other_kg"],
            }
            total_share = total_kg or 0.0
            category_cards: list[dict] = []
            for key in ("transport", "electricity", "food", "other"):
                current_value = category_values[key]
                previous_value = previous_month[f"{key}_kg"]
                if previous_value > 0:
                    pct_change = round(((current_value - previous_value) / previous_value) * 100, 1)
                    if pct_change > 0:
                        comparison = f"↑ {abs(pct_change):.1f}% vs last month"
                        comparison_class = "negative"
                    elif pct_change < 0:
                        comparison = f"↓ {abs(pct_change):.1f}% vs last month"
                        comparison_class = "positive"
                    else:
                        comparison = "No change vs last month"
                        comparison_class = "neutral"
                else:
                    comparison = "↑ new this month" if current_value > 0 else "↓ vs last month"
                    comparison_class = "negative" if current_value > 0 else "positive"

                spark = daily_series[key][-7:]
                if len(spark) < 7:
                    spark = [0.0] * (7 - len(spark)) + spark

                category_cards.append(
                    {
                        "key": key,
                        "label": CATEGORY_META[key]["label"],
                        "icon": CATEGORY_META[key]["icon"],
                        "color": CATEGORY_META[key]["color"],
                        "current_kg": round(current_value, 1),
                        "share_pct": round((current_value / total_share) * 100, 1) if total_share > 0 else 0.0,
                        "comparison": comparison,
                        "comparison_class": comparison_class,
                        "sparkline": spark,
                    }
                )

            donut_categories = [
                {
                    "label": CATEGORY_META[key]["label"],
                    "kg": round(category_values[key], 1),
                    "pct": round((category_values[key] / total_share) * 100, 1) if total_share > 0 else 0.0,
                    "color": CATEGORY_META[key]["color"],
                }
                for key in ("transport", "electricity", "food", "other")
            ]

            top_activities = _top_activities(cursor, user_id, _month_start(today.year, today.month), _next_month_start(today.year, today.month))
            for activity in top_activities:
                activity["goal_pct"] = min(
                    round((float(activity["amount"]) / max(1.0, goal_kg / 30.0)) * 100, 1),
                    100.0,
                )
                activity["icon"] = activity.get("icon") or CATEGORY_META["other"]["icon"]

            fallback_context.update(
                {
                    "current_month_label": today.strftime("%B %Y"),
                    "month_goal_kg": round(goal_kg, 1),
                    "total_kg": round(total_kg, 1),
                    "last_total_kg": round(last_total_kg, 1),
                    "vs_last_month_pct": vs_last_month_pct,
                    "vs_last_month_label": vs_last_month_label,
                    "vs_last_month_class": vs_last_month_class,
                    "daily_average_kg": daily_average_kg,
                    "goal_progress_pct": goal_progress_pct,
                    "goal_progress_width": goal_progress_width,
                    "month_goal_remaining": month_goal_remaining,
                    "current_month": current_month,
                    "month_series": month_series,
                    "category_cards": category_cards,
                    "donut_categories": donut_categories,
                    "top_activities": top_activities,
                    "monthly_goal_kg": round(goal_kg, 1),
                    "daily_chart_labels": daily_series["labels"],
                    "daily_chart_transport": daily_series["transport"],
                    "daily_chart_electricity": daily_series["electricity"],
                    "daily_chart_food": daily_series["food"],
                    "daily_chart_other": daily_series["other"],
                }
            )
        finally:
            cursor.close()
    except Exception:
        current_app.logger.exception("Failed to render carbon overview")
        fallback_context["page_error"] = "We could not load the latest carbon overview data right now."

    return render_template("footprint/carbon_overview.html", **fallback_context)
