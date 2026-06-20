from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
import os
from typing import Any

import mysql.connector
from mysql.connector import Error as MySQLError
from dotenv import load_dotenv

from flask import current_app, has_app_context

CATEGORY_ORDER = ("transport", "electricity", "food", "other")

_DOTENV_LOADED = False


def _load_env() -> None:
    global _DOTENV_LOADED
    if _DOTENV_LOADED:
        return
    env_path = Path(__file__).resolve().parents[2] / ".env"
    load_dotenv(env_path, override=False)
    _DOTENV_LOADED = True


def _db_setting(name: str, default: str) -> str:
    if has_app_context():
        value = current_app.config.get(name)
        if value is not None and str(value).strip():
            return str(value).strip()

    _load_env()
    return str(os.getenv(name, default) or default).strip()


def get_db_connection():
    """Create a raw mysql-connector connection using app config/env values."""
    host = _db_setting("MYSQL_HOST", "localhost")
    user = _db_setting("MYSQL_USER", "root")
    password = _db_setting("MYSQL_PASSWORD", "")
    database = _db_setting("MYSQL_DB", "ecotrack_ai")
    port = int(_db_setting("MYSQL_PORT", "3306"))
    return mysql.connector.connect(
        host=host,
        user=user,
        password=password,
        database=database,
        port=port,
    )


def _table_exists(cursor, table_name: str) -> bool:
    cursor.execute("SHOW TABLES LIKE %s", (table_name,))
    return cursor.fetchone() is not None


def _table_columns(cursor, table_name: str) -> set[str]:
    cursor.execute(f"SHOW COLUMNS FROM {table_name}")
    return {str(row.get("Field") or "").lower() for row in (cursor.fetchall() or [])}


def _pick_existing(columns: set[str], options: list[str]) -> str | None:
    for option in options:
        if option.lower() in columns:
            return option
    return None


def _normalize_date(value: Any) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value or "").strip()
    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return date.today()


def _build_activity_name(cursor, table_name: str, columns: set[str]) -> str:
    if table_name == "transport_logs":
        route_col = _pick_existing(columns, ["route_label", "notes"])
        origin_col = _pick_existing(columns, ["origin_name", "origin", "from_location"])
        destination_col = _pick_existing(columns, ["destination_name", "destination", "to_location"])
        mode_col = _pick_existing(columns, ["transport_mode", "mode"])
        if route_col:
            return f"COALESCE(NULLIF(TRIM(`{route_col}`), ''), 'Transport trip')"
        if origin_col and destination_col:
            return f"COALESCE(CONCAT(COALESCE(`{origin_col}`, ''), ' -> ', COALESCE(`{destination_col}`, '')), 'Transport trip')"
        if mode_col:
            return f"COALESCE(NULLIF(TRIM(`{mode_col}`), ''), 'Transport trip')"
        return "'Transport trip'"

    if table_name == "electricity_logs":
        appliance_col = _pick_existing(columns, ["appliance_name"])
        if appliance_col:
            return f"COALESCE(NULLIF(TRIM(`{appliance_col}`), ''), 'Electricity')"
        return "'Electricity'"

    if table_name == "meal_logs":
        meal_col = _pick_existing(columns, ["meal_type"])
        if meal_col:
            return f"COALESCE(NULLIF(TRIM(`{meal_col}`), ''), 'Meal')"
        return "'Meal'"

    if table_name in {"user_activity", "activity_logs"}:
        name_col = _pick_existing(columns, ["activity_name", "notes", "description", "category"])
        if name_col:
            return f"COALESCE(NULLIF(TRIM(`{name_col}`), ''), 'Other activity')"
        return "'Other activity'"

    return "'Activity'"


def _append_rows(
    rows: list[dict[str, Any]],
    cursor,
    table_name: str,
    user_id: int,
    start_date: date,
    end_date: date,
    category: str,
    amount_expr: str,
    co2_expr: str,
    unit: str,
    date_column: str,
    name_expr: str,
    extra_where: str = "",
) -> None:
    sql = (
        f"SELECT id, {name_expr} AS activity_name, {amount_expr} AS amount, "
        f"{unit!r} AS unit, {co2_expr} AS co2_kg, DATE(`{date_column}`) AS logged_at "
        f"FROM {table_name} "
        f"WHERE user_id=%s AND DATE(`{date_column}`) BETWEEN %s AND %s"
    )
    if extra_where:
        sql += f" AND {extra_where}"
    sql += f" ORDER BY `{date_column}` DESC, id DESC"
    cursor.execute(sql, (user_id, start_date, end_date))
    for row in cursor.fetchall() or []:
        row_date = _normalize_date(row.get("logged_at"))
        amount_value = float(row.get("amount") or 0)
        co2_value = float(row.get("co2_kg") or 0)
        rows.append(
            {
                "id": row.get("id"),
                "category": category,
                "activity_name": row.get("activity_name") or category.title(),
                "amount": round(amount_value, 2),
                "unit": row.get("unit") or unit,
                "co2_kg": round(co2_value, 2),
                "logged_at": row_date,
            }
        )


def _co2_row(
    row_id: int,
    log_dt: date,
    category: str,
    co2_value: float,
    activity_name: str,
) -> dict[str, Any]:
    return {
        "id": row_id,
        "category": category,
        "activity_name": activity_name,
        "amount": round(co2_value, 2),
        "unit": "kg",
        "co2_kg": round(co2_value, 2),
        "logged_at": log_dt,
    }


def get_activity_logs(user_id: int, start_date: date, end_date: date) -> list[dict[str, Any]]:
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        rows: list[dict[str, Any]] = []

        try:
            if _table_exists(cursor, "transport_logs"):
                transport_cols = _table_columns(cursor, "transport_logs")
                transport_date = _pick_existing(transport_cols, ["trip_date", "date", "logged_at", "created_at"])
                transport_amount = _pick_existing(transport_cols, ["distance_km", "co2_kg"])
                if transport_date and transport_amount:
                    _append_rows(
                        rows,
                        cursor,
                        "transport_logs",
                        user_id,
                        start_date,
                        end_date,
                        "transport",
                        f"`{transport_amount}`",
                        "co2_kg",
                        "km" if transport_amount == "distance_km" else "kg",
                        transport_date,
                        _build_activity_name(cursor, "transport_logs", transport_cols),
                    )
        except MySQLError:
            pass

        try:
            if _table_exists(cursor, "electricity_logs"):
                electricity_cols = _table_columns(cursor, "electricity_logs")
                electricity_date = _pick_existing(electricity_cols, ["logged_at", "created_at"])
                electricity_amount = _pick_existing(electricity_cols, ["energy_kwh", "co2_kg"])
                if electricity_date and electricity_amount:
                    _append_rows(
                        rows,
                        cursor,
                        "electricity_logs",
                        user_id,
                        start_date,
                        end_date,
                        "electricity",
                        f"`{electricity_amount}`",
                        "co2_kg",
                        "kWh" if electricity_amount == "energy_kwh" else "kg",
                        electricity_date,
                        _build_activity_name(cursor, "electricity_logs", electricity_cols),
                    )
        except MySQLError:
            pass

        try:
            if _table_exists(cursor, "meal_logs"):
                meal_cols = _table_columns(cursor, "meal_logs")
                meal_date = _pick_existing(meal_cols, ["log_date", "created_at"])
                meal_amount = _pick_existing(meal_cols, ["total_co2", "total_kg"])
                if meal_date and meal_amount:
                    _append_rows(
                        rows,
                        cursor,
                        "meal_logs",
                        user_id,
                        start_date,
                        end_date,
                        "food",
                        f"`{meal_amount}`",
                        f"`{meal_amount}`",
                        "kg",
                        meal_date,
                        _build_activity_name(cursor, "meal_logs", meal_cols),
                    )
        except MySQLError:
            pass

        try:
            if _table_exists(cursor, "user_activity"):
                activity_cols = _table_columns(cursor, "user_activity")
                activity_date = _pick_existing(activity_cols, ["activity_date", "created_at"])
                activity_amount = _pick_existing(activity_cols, ["co2_kg"])
                if activity_date and activity_amount:
                    _append_rows(
                        rows,
                        cursor,
                        "user_activity",
                        user_id,
                        start_date,
                        end_date,
                        "other",
                        f"`{activity_amount}`",
                        "co2_kg",
                        "kg",
                        activity_date,
                        _build_activity_name(cursor, "user_activity", activity_cols),
                        "LOWER(category) NOT IN ('transport', 'electricity', 'food')",
                    )
        except MySQLError:
            pass

        if rows:
            rows.sort(key=lambda item: (_normalize_date(item.get("logged_at")), int(item.get("id") or 0)), reverse=True)
            return rows

        try:
            if _table_exists(cursor, "activity_logs"):
                activity_cols = _table_columns(cursor, "activity_logs")
                activity_date = _pick_existing(activity_cols, ["logged_at", "created_at"])
                activity_amount = _pick_existing(activity_cols, ["co2_kg", "amount"])
                if activity_date and activity_amount:
                    cursor.execute(
                        f"""
                        SELECT id, category, activity_name, amount, unit, {activity_amount} AS co2_kg, {activity_date} AS logged_at
                        FROM activity_logs
                        WHERE user_id=%s AND DATE({activity_date}) BETWEEN %s AND %s
                        ORDER BY {activity_date} DESC, id DESC
                        """,
                        (user_id, start_date, end_date),
                    )
                    fallback_rows = cursor.fetchall() or []
                    normalized: list[dict[str, Any]] = []
                    for row in fallback_rows:
                        normalized.append(
                            {
                                "id": row.get("id"),
                                "category": (row.get("category") or "other").lower(),
                                "activity_name": row.get("activity_name") or row.get("category") or "Activity",
                                "amount": float(row.get("amount") or 0),
                                "unit": row.get("unit") or "kg",
                                "co2_kg": float(row.get("co2_kg") or 0),
                                "logged_at": _normalize_date(row.get("logged_at")),
                            }
                        )
                    if normalized:
                        return normalized
        except MySQLError:
            pass

        try:
            if _table_exists(cursor, "emission_logs"):
                columns = _table_columns(cursor, "emission_logs")
                date_column = _pick_existing(columns, ["log_date", "date", "logged_at", "created_at"])
                if not date_column:
                    return []

                select_columns = [date_column]
                for col in ("transport_kg", "electricity_kg", "food_kg", "other_kg", "total_kg"):
                    if col in columns:
                        select_columns.append(col)

                cursor.execute(
                    f"""
                    SELECT {", ".join(select_columns)}
                    FROM emission_logs
                    WHERE user_id=%s AND DATE({date_column}) BETWEEN %s AND %s
                    ORDER BY {date_column} DESC
                    """,
                    (user_id, start_date, end_date),
                )
                summary_rows = cursor.fetchall() or []

                normalized = []
                seq = 1
                for row in summary_rows:
                    log_dt = _normalize_date(row.get(date_column))
                    transport = float(row.get("transport_kg") or 0)
                    electricity = float(row.get("electricity_kg") or 0)
                    food = float(row.get("food_kg") or 0)
                    other = float(row.get("other_kg") or 0)
                    total = float(row.get("total_kg") or 0)

                    remainder_other = max(total - (transport + electricity + food + other), 0.0)
                    other_total = other + remainder_other

                    for category, value, label in (
                        ("transport", transport, "Daily transport total"),
                        ("electricity", electricity, "Daily electricity total"),
                        ("food", food, "Daily food total"),
                        ("other", other_total, "Daily other total"),
                    ):
                        if value <= 0:
                            continue
                        normalized.append(_co2_row(seq, log_dt, category, value, label))
                        seq += 1

                return normalized
        except MySQLError:
            pass

        return []
    except MySQLError:
        return []
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


def get_daily_goal(user_id: int) -> float:
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        if not _table_exists(cursor, "daily_goals"):
            return 10.0
        columns = _table_columns(cursor, "daily_goals")
        goal_col = _pick_existing(columns, ["target_kg", "daily_limit_kg", "daily_goal_kg"])
        if not goal_col:
            return 10.0
        cursor.execute(
            f"SELECT {goal_col} FROM daily_goals WHERE user_id=%s",
            (user_id,),
        )
        row = cursor.fetchone()
        if not row or row.get(goal_col) is None:
            return 10.0
        return float(row.get(goal_col) or 10.0)
    except MySQLError:
        return 10.0
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


def get_ai_insights(user_id: int, limit: int = 5) -> list[dict[str, Any]]:
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        if _table_exists(cursor, "ai_insights"):
            cursor.execute(
                """
                SELECT message, insight_type, created_at
                FROM ai_insights
                WHERE user_id=%s
                ORDER BY created_at DESC
                LIMIT %s
                """,
                (user_id, int(limit)),
            )
            rows = cursor.fetchall() or []
            if rows:
                return rows
    except MySQLError:
        rows = []
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()

    try:
        from app.utils.recommendation_engine import get_recommendations

        payload = get_recommendations(user_id)
        recommendations = (payload or {}).get("recommendations") or []
        breakdown = (payload or {}).get("breakdown") or {}
        generated_at = datetime.now()
        fallback_insights: list[dict[str, Any]] = []

        for item in recommendations[: max(int(limit), 1)]:
            fallback_insights.append(
                {
                    "message": str(item.get("action") or "").strip(),
                    "insight_type": "recommendation",
                    "created_at": generated_at,
                }
            )

        if fallback_insights:
            return fallback_insights

        if breakdown and isinstance(breakdown, dict):
            top_source = None
            top_pct = 0.0
            top_kg = 0.0
            for source, values in breakdown.items():
                pct = float((values or {}).get("pct") or 0)
                kg = float((values or {}).get("kg") or 0)
                if pct >= top_pct:
                    top_source = str(source).title()
                    top_pct = pct
                    top_kg = kg

            if top_source:
                fallback_insights.append(
                    {
                        "message": f"{top_source} is your biggest source this month at {top_kg:.2f} kg CO2.",
                        "insight_type": "trend",
                        "created_at": generated_at,
                    }
                )

            if len(fallback_insights) < max(int(limit), 1):
                fallback_insights.append(
                    {
                        "message": "Keep logging transport, electricity, and food so the report can surface sharper insights.",
                        "insight_type": "general",
                        "created_at": generated_at,
                    }
                )

        return fallback_insights[: max(int(limit), 1)]
    except Exception:
        return []


def _to_date(value: Any) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return datetime.strptime(str(value), "%Y-%m-%d").date()


def compute_report_stats(
    logs: list[dict[str, Any]],
    daily_limit: float,
    start_date: date,
    end_date: date,
) -> dict[str, Any]:
    start_day = _to_date(start_date)
    end_day = _to_date(end_date)
    total_days = max((end_day - start_day).days + 1, 1)

    daily_totals: dict[date, float] = {}
    cursor_day = start_day
    while cursor_day <= end_day:
        daily_totals[cursor_day] = 0.0
        cursor_day += timedelta(days=1)

    category_totals = {key: 0.0 for key in CATEGORY_ORDER}

    for row in logs:
        log_date = _to_date(row.get("logged_at"))
        co2_value = float(row.get("co2_kg") or 0)
        if log_date in daily_totals:
            daily_totals[log_date] += co2_value

        category = (row.get("category") or "other").lower()
        if category not in category_totals:
            category = "other"
        category_totals[category] += co2_value

    total_co2 = sum(category_totals.values())
    daily_avg = total_co2 / total_days

    if daily_totals:
        peak_date, peak_val = max(daily_totals.items(), key=lambda item: item[1])
    else:
        peak_date, peak_val = start_day, 0.0

    non_zero_days = [(day, val) for day, val in daily_totals.items() if val > 0]
    if non_zero_days:
        best_date, best_val = min(non_zero_days, key=lambda item: item[1])
    elif daily_totals:
        best_date, best_val = min(daily_totals.items(), key=lambda item: item[1])
    else:
        best_date, best_val = start_day, 0.0

    days_on_target = sum(1 for val in daily_totals.values() if val <= daily_limit)
    period_goal = daily_limit * total_days

    if total_co2 <= period_goal * 0.75:
        risk_badge = "Low"
        risk_color = "green"
    elif total_co2 <= period_goal:
        risk_badge = "Moderate"
        risk_color = "yellow"
    else:
        risk_badge = "High"
        risk_color = "red"

    breakdown = {}
    for category in CATEGORY_ORDER:
        kg = category_totals[category]
        pct = (kg / total_co2 * 100) if total_co2 > 0 else 0
        breakdown[category] = {"kg": round(kg, 2), "pct": round(pct, 2)}

    return {
        "total_co2": round(total_co2, 2),
        "daily_avg": round(daily_avg, 2),
        "peak_day": {"date": peak_date, "co2": round(peak_val, 2)},
        "best_day": {"date": best_date, "co2": round(best_val, 2)},
        "days_on_target": int(days_on_target),
        "total_days": int(total_days),
        "breakdown": breakdown,
        "risk_badge": risk_badge,
        "risk_color": risk_color,
    }


def enrich_logs_with_status(logs: list[dict[str, Any]], daily_limit: float) -> list[dict[str, Any]]:
    enriched: list[dict[str, Any]] = []
    for row in logs:
        co2_value = float(row.get("co2_kg") or 0)
        item = dict(row)
        if co2_value > daily_limit:
            item["status"] = "over"
        elif co2_value > daily_limit * 0.8:
            item["status"] = "near"
        else:
            item["status"] = "under"
        enriched.append(item)
    return enriched


def build_monthly_trends(logs: list[dict[str, Any]], daily_limit: float) -> list[dict[str, Any]]:
    grouped: dict[str, dict[str, Any]] = defaultdict(lambda: {"total": 0.0, "days": set()})

    for row in logs:
        log_dt = row.get("logged_at")
        log_day = _to_date(log_dt)
        key = log_day.strftime("%Y-%m")
        grouped[key]["total"] += float(row.get("co2_kg") or 0)
        grouped[key]["days"].add(log_day)

    output: list[dict[str, Any]] = []
    for key in sorted(grouped.keys(), reverse=True):
        year, month = key.split("-")
        month_day = date(int(year), int(month), 1)
        total = grouped[key]["total"]
        days_logged = max(len(grouped[key]["days"]), 1)
        avg_day = total / days_logged
        goal_for_logged_days = daily_limit * days_logged
        if total <= goal_for_logged_days:
            vs_goal = f"On target ({goal_for_logged_days - total:.2f} kg below)"
        else:
            vs_goal = f"Over target (+{total - goal_for_logged_days:.2f} kg)"

        output.append(
            {
                "month": month_day.strftime("%b %Y"),
                "total_co2": round(total, 2),
                "avg_day": round(avg_day, 2),
                "days_logged": days_logged,
                "vs_goal": vs_goal,
            }
        )

    return output
