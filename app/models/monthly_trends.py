"""Monthly trends data access helpers."""
from __future__ import annotations

import calendar
from collections import defaultdict
from datetime import date, datetime

from pymysql.err import OperationalError

from app.extensions import mysql


def create_cursor():
    return mysql.connection.cursor()


def _table_exists(cursor, table_name: str) -> bool:
    cursor.execute("SHOW TABLES LIKE %s", (table_name,))
    return cursor.fetchone() is not None


def _table_columns(cursor, table_name: str) -> set[str]:
    cursor.execute(f"SHOW COLUMNS FROM {table_name}")
    return {str(row["Field"]).lower() for row in (cursor.fetchall() or [])}


def _first_available(columns: set[str], candidates: tuple[str, ...]) -> str | None:
    for candidate in candidates:
        if candidate in columns:
            return candidate
    return None


def _date_expr(columns: set[str], candidates: tuple[str, ...], fallback_date_columns: tuple[str, ...] = ()) -> str | None:
    column = _first_available(columns, candidates)
    if column:
        return column if column == "activity_date" or column == "trip_date" else f"DATE({column})"
    fallback = _first_available(columns, fallback_date_columns)
    if fallback:
        if fallback.startswith("DATE("):
            return fallback
        return f"DATE({fallback})"
    return None


def _fetch_goal_kg(cursor, user_id: int) -> float:
    if not _table_exists(cursor, "users"):
        return 270.0
    goal_columns = _table_columns(cursor, "users")
    if "monthly_goal_kg" not in goal_columns:
        return 270.0
    cursor.execute("SELECT COALESCE(monthly_goal_kg, 270) AS goal_kg FROM users WHERE id = %s", (user_id,))
    row = cursor.fetchone() or {}
    return float(row.get("goal_kg") or 270.0)


def _sum_month(cursor, table_name: str, date_expression: str, user_id: int, year: int, month: int, where_clause: str = "") -> float:
    sql = f"""
        SELECT COALESCE(SUM(co2_kg), 0) AS total
        FROM {table_name}
        WHERE user_id = %s
          AND YEAR({date_expression}) = %s
          AND MONTH({date_expression}) = %s
    """
    if where_clause:
        sql += f" AND ({where_clause})"
    cursor.execute(sql, (user_id, year, month))
    row = cursor.fetchone() or {}
    return float(row.get("total") or 0)


def _month_keys(cursor, user_id: int) -> set[tuple[int, int]]:
    month_keys: set[tuple[int, int]] = set()

    if _table_exists(cursor, "transport_logs"):
        columns = _table_columns(cursor, "transport_logs")
        date_expr = _date_expr(columns, ("trip_date", "date", "logged_at", "created_at"))
        if date_expr:
            cursor.execute(
                f"""
                SELECT DISTINCT YEAR({date_expr}) AS year, MONTH({date_expr}) AS month
                FROM transport_logs
                WHERE user_id = %s
                """,
                (user_id,),
            )
            month_keys.update((int(row["year"]), int(row["month"])) for row in (cursor.fetchall() or []))

    if _table_exists(cursor, "electricity_logs"):
        columns = _table_columns(cursor, "electricity_logs")
        date_expr = _date_expr(columns, ("logged_at", "created_at"))
        if date_expr:
            cursor.execute(
                f"""
                SELECT DISTINCT YEAR({date_expr}) AS year, MONTH({date_expr}) AS month
                FROM electricity_logs
                WHERE user_id = %s
                """,
                (user_id,),
            )
            month_keys.update((int(row["year"]), int(row["month"])) for row in (cursor.fetchall() or []))

    if _table_exists(cursor, "user_activity"):
        columns = _table_columns(cursor, "user_activity")
        date_expr = _date_expr(columns, ("activity_date", "created_at"))
        if date_expr and "category" in columns:
            cursor.execute(
                f"""
                SELECT DISTINCT YEAR({date_expr}) AS year, MONTH({date_expr}) AS month
                FROM user_activity
                WHERE user_id = %s AND LOWER(category) = 'food'
                """,
                (user_id,),
            )
            month_keys.update((int(row["year"]), int(row["month"])) for row in (cursor.fetchall() or []))
    elif _table_exists(cursor, "emission_logs"):
        columns = _table_columns(cursor, "emission_logs")
        date_expr = _date_expr(columns, ("log_date", "date", "logged_at", "created_at"))
        if date_expr and "food_kg" in columns:
            cursor.execute(
                f"""
                SELECT DISTINCT YEAR({date_expr}) AS year, MONTH({date_expr}) AS month
                FROM emission_logs
                WHERE user_id = %s
                """,
                (user_id,),
            )
            month_keys.update((int(row["year"]), int(row["month"])) for row in (cursor.fetchall() or []))

    return month_keys


def _monthly_rows(cursor, user_id: int) -> list[dict[str, float | int | str]]:
    month_keys = sorted(_month_keys(cursor, user_id))
    if not month_keys:
        return []

    goal_kg = _fetch_goal_kg(cursor, user_id)
    rows: list[dict[str, float | int | str]] = []

    transport_columns = _table_columns(cursor, "transport_logs") if _table_exists(cursor, "transport_logs") else set()
    electricity_columns = _table_columns(cursor, "electricity_logs") if _table_exists(cursor, "electricity_logs") else set()
    user_activity_columns = _table_columns(cursor, "user_activity") if _table_exists(cursor, "user_activity") else set()
    emission_columns = _table_columns(cursor, "emission_logs") if _table_exists(cursor, "emission_logs") else set()

    transport_date_expr = _date_expr(transport_columns, ("trip_date", "date", "logged_at", "created_at"))
    electricity_date_expr = _date_expr(electricity_columns, ("logged_at", "created_at"))
    food_date_expr = _date_expr(user_activity_columns, ("activity_date", "created_at"))
    emission_date_expr = _date_expr(emission_columns, ("log_date", "date", "logged_at", "created_at"))

    for year, month in month_keys:
        transport_kg = 0.0
        electricity_kg = 0.0
        food_kg = 0.0

        if transport_date_expr:
            transport_kg = _sum_month(cursor, "transport_logs", transport_date_expr, user_id, year, month)

        if electricity_date_expr:
            electricity_kg = _sum_month(cursor, "electricity_logs", electricity_date_expr, user_id, year, month)

        if food_date_expr and "category" in user_activity_columns:
            food_kg = _sum_month(
                cursor,
                "user_activity",
                food_date_expr,
                user_id,
                year,
                month,
                "LOWER(category) = 'food'",
            )
        elif emission_date_expr and "food_kg" in emission_columns:
            cursor.execute(
                f"""
                SELECT COALESCE(SUM(food_kg), 0) AS total
                FROM emission_logs
                WHERE user_id = %s
                  AND YEAR({emission_date_expr}) = %s
                  AND MONTH({emission_date_expr}) = %s
                """,
                (user_id, year, month),
            )
            row = cursor.fetchone() or {}
            food_kg = float(row.get("total") or 0)

        total_kg = round(transport_kg + electricity_kg + food_kg, 2)
        rows.append(
            {
                "year": year,
                "month": month,
                "month_label": calendar.month_abbr[month],
                "transport_kg": round(transport_kg, 2),
                "food_kg": round(food_kg, 2),
                "electricity_kg": round(electricity_kg, 2),
                "total_kg": total_kg,
                "goal_kg": round(goal_kg, 2),
            }
        )

    return rows


def _upsert_monthly_summary(user_id: int, row: dict[str, float | int | str]) -> None:
    cursor = create_cursor()
    try:
        cursor.execute(
            """
            INSERT INTO monthly_summaries (user_id, year, month, transport_kg, food_kg, electricity_kg, total_kg, goal_kg)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                transport_kg = VALUES(transport_kg),
                food_kg = VALUES(food_kg),
                electricity_kg = VALUES(electricity_kg),
                total_kg = VALUES(total_kg),
                goal_kg = VALUES(goal_kg),
                updated_at = NOW()
            """,
            (
                user_id,
                int(row["year"]),
                int(row["month"]),
                float(row["transport_kg"] or 0),
                float(row["food_kg"] or 0),
                float(row["electricity_kg"] or 0),
                float(row["total_kg"] or 0),
                float(row["goal_kg"] or 270),
            ),
        )
        mysql.connection.commit()
    finally:
        cursor.close()


def refresh_monthly_summary(user_id, year, month) -> None:
    cursor = create_cursor()
    try:
        rows = _monthly_rows(cursor, int(user_id))
    finally:
        cursor.close()

    target = next((row for row in rows if int(row["year"]) == int(year) and int(row["month"]) == int(month)), None)
    if not target:
        return
    _upsert_monthly_summary(int(user_id), target)


def get_monthly_summaries(user_id, limit=6):
    cursor = create_cursor()
    try:
        rows = _monthly_rows(cursor, int(user_id))
    finally:
        cursor.close()

    output = []
    for row in rows[-int(limit):]:
        output.append(
            {
                "year": int(row["year"]),
                "month": int(row["month"]),
                "transport_kg": float(row["transport_kg"] or 0),
                "food_kg": float(row["food_kg"] or 0),
                "electricity_kg": float(row["electricity_kg"] or 0),
                "total_kg": float(row["total_kg"] or 0),
                "goal_kg": float(row["goal_kg"] or 0),
                "month_label": str(row["month_label"]),
            }
        )
    return output


def sync_emission_logs_for_date(user_id, log_date) -> None:
    parsed_log_date = log_date
    if isinstance(log_date, str):
        parsed_log_date = datetime.strptime(log_date, "%Y-%m-%d").date()
    elif isinstance(log_date, datetime):
        parsed_log_date = log_date.date()
    elif not isinstance(log_date, date):
        raise ValueError("log_date must be a date, datetime, or YYYY-MM-DD string")

    cursor = create_cursor()
    try:
        transport_kg = 0.0
        food_kg = 0.0
        electricity_kg = 0.0

        if _table_exists(cursor, "transport_logs"):
            columns = _table_columns(cursor, "transport_logs")
            date_expr = _date_expr(columns, ("trip_date", "date", "logged_at", "created_at"))
            if date_expr:
                transport_kg = _sum_month(cursor, "transport_logs", date_expr, int(user_id), parsed_log_date.year, parsed_log_date.month)

        if _table_exists(cursor, "user_activity"):
            columns = _table_columns(cursor, "user_activity")
            date_expr = _date_expr(columns, ("activity_date", "created_at"))
            if date_expr and "category" in columns:
                food_kg = _sum_month(
                    cursor,
                    "user_activity",
                    date_expr,
                    int(user_id),
                    parsed_log_date.year,
                    parsed_log_date.month,
                    "LOWER(category) = 'food'",
                )
        elif _table_exists(cursor, "emission_logs"):
            columns = _table_columns(cursor, "emission_logs")
            date_expr = _date_expr(columns, ("log_date", "date", "logged_at", "created_at"))
            if date_expr and "food_kg" in columns:
                cursor.execute(
                    f"""
                    SELECT COALESCE(SUM(food_kg), 0) AS total
                    FROM emission_logs
                    WHERE user_id = %s
                      AND YEAR({date_expr}) = %s
                      AND MONTH({date_expr}) = %s
                    """,
                    (int(user_id), parsed_log_date.year, parsed_log_date.month),
                )
                row = cursor.fetchone() or {}
                food_kg = float(row.get("total") or 0)

        if _table_exists(cursor, "electricity_logs"):
            columns = _table_columns(cursor, "electricity_logs")
            date_expr = _date_expr(columns, ("logged_at", "created_at"))
            if date_expr:
                electricity_kg = _sum_month(cursor, "electricity_logs", date_expr, int(user_id), parsed_log_date.year, parsed_log_date.month)

        cursor.execute(
            """
            INSERT INTO emission_logs (user_id, log_date, transport_kg, food_kg, electricity_kg)
            VALUES (%s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                transport_kg = VALUES(transport_kg),
                food_kg = VALUES(food_kg),
                electricity_kg = VALUES(electricity_kg)
            """,
            (int(user_id), parsed_log_date, transport_kg, food_kg, electricity_kg),
        )
        mysql.connection.commit()
    finally:
        cursor.close()

    refresh_monthly_summary(user_id, parsed_log_date.year, parsed_log_date.month)
