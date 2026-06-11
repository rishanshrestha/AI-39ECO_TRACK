from __future__ import annotations

from calendar import monthrange
from datetime import date, datetime, timedelta
from typing import Any

from app.extensions import mysql


def _table_exists(cursor, table_name: str) -> bool:
    cursor.execute("SHOW TABLES LIKE %s", (table_name,))
    return cursor.fetchone() is not None


def _month_window(today: date) -> tuple[date, date, int]:
    days_in_month = monthrange(today.year, today.month)[1]
    first_day = today.replace(day=1)
    next_month = first_day + timedelta(days=days_in_month)
    return first_day, next_month, days_in_month


def _coerce_day(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return None


def _sum_query(cursor, query: str, params: tuple[Any, ...]) -> float:
    cursor.execute(query, params)
    row = cursor.fetchone() or {}
    return float(row.get("total") or 0.0)


def get_monthly_footprint_summary(user_id: int) -> dict[str, Any]:
    today = date.today()
    month_start, next_month_start, days_in_month = _month_window(today)
    daily_goal = 10.0

    cursor = mysql.connection.cursor()
    try:
        has_transport_logs = _table_exists(cursor, "transport_logs")
        has_electricity_logs = _table_exists(cursor, "electricity_logs")
        has_user_activity = _table_exists(cursor, "user_activity")

        transport_kg = 0.0
        electricity_kg = 0.0
        food_kg = 0.0
        daily_totals: dict[date, float] = {}

        if has_transport_logs:
            transport_kg = _sum_query(
                cursor,
                """
                SELECT COALESCE(SUM(co2_kg), 0) AS total
                FROM transport_logs
                WHERE user_id = %s
                  AND trip_date >= %s
                  AND trip_date < %s
                """,
                (user_id, month_start, next_month_start),
            )
            cursor.execute(
                """
                SELECT trip_date AS day_key, COALESCE(SUM(co2_kg), 0) AS total
                FROM transport_logs
                WHERE user_id = %s
                  AND trip_date >= %s
                  AND trip_date <= %s
                GROUP BY trip_date
                """,
                (user_id, month_start, today),
            )
            for row in cursor.fetchall() or []:
                day_key = _coerce_day(row.get("day_key"))
                if day_key:
                    daily_totals[day_key] = daily_totals.get(day_key, 0.0) + float(row.get("total") or 0.0)

        if has_electricity_logs:
            electricity_kg = _sum_query(
                cursor,
                """
                SELECT COALESCE(SUM(co2_kg), 0) AS total
                FROM electricity_logs
                WHERE user_id = %s
                  AND DATE(logged_at) >= %s
                  AND DATE(logged_at) < %s
                """,
                (user_id, month_start, next_month_start),
            )
            cursor.execute(
                """
                SELECT DATE(logged_at) AS day_key, COALESCE(SUM(co2_kg), 0) AS total
                FROM electricity_logs
                WHERE user_id = %s
                  AND DATE(logged_at) >= %s
                  AND DATE(logged_at) <= %s
                GROUP BY DATE(logged_at)
                """,
                (user_id, month_start, today),
            )
            for row in cursor.fetchall() or []:
                day_key = _coerce_day(row.get("day_key"))
                if day_key:
                    daily_totals[day_key] = daily_totals.get(day_key, 0.0) + float(row.get("total") or 0.0)

        if has_user_activity:
            food_kg = _sum_query(
                cursor,
                """
                SELECT COALESCE(SUM(co2_kg), 0) AS total
                FROM user_activity
                WHERE user_id = %s
                  AND LOWER(category) = 'food'
                  AND COALESCE(activity_date, DATE(created_at)) >= %s
                  AND COALESCE(activity_date, DATE(created_at)) < %s
                """,
                (user_id, month_start, next_month_start),
            )
            cursor.execute(
                """
                SELECT COALESCE(activity_date, DATE(created_at)) AS day_key,
                       COALESCE(SUM(co2_kg), 0) AS total
                FROM user_activity
                WHERE user_id = %s
                  AND LOWER(category) = 'food'
                  AND COALESCE(activity_date, DATE(created_at)) >= %s
                  AND COALESCE(activity_date, DATE(created_at)) <= %s
                GROUP BY COALESCE(activity_date, DATE(created_at))
                """,
                (user_id, month_start, today),
            )
            for row in cursor.fetchall() or []:
                day_key = _coerce_day(row.get("day_key"))
                if day_key:
                    daily_totals[day_key] = daily_totals.get(day_key, 0.0) + float(row.get("total") or 0.0)

        total_kg = round(transport_kg + electricity_kg + food_kg, 2)
        daily_average = round(total_kg / max(1, today.day), 2)
        monthly_target = round(daily_goal * days_in_month, 2)

        sources = [
            ("Transport", round(transport_kg, 2)),
            ("Electricity", round(electricity_kg, 2)),
            ("Food", round(food_kg, 2)),
        ]
        biggest_source, biggest_value = max(sources, key=lambda item: item[1])

        days_on_target = 0
        for offset in range(today.day):
            day_key = month_start + timedelta(days=offset)
            if daily_totals.get(day_key, 0.0) <= daily_goal:
                days_on_target += 1

        return {
            "month_year": today.strftime("%B %Y"),
            "total_co2": total_kg,
            "transport_co2": round(transport_kg, 2),
            "electricity_co2": round(electricity_kg, 2),
            "food_co2": round(food_kg, 2),
            "daily_avg": daily_average,
            "daily_goal": daily_goal,
            "monthly_target": monthly_target,
            "biggest_source": biggest_source,
            "biggest_value": round(biggest_value, 2),
            "days_on_target": days_on_target,
            "total_days": today.day,
            "city": "Kathmandu",
        }
    finally:
        cursor.close()
