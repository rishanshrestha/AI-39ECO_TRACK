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


def _calculate_sustainability_score(summary: dict[str, Any]) -> int:
    total_kg = float(summary.get("total_co2") or 0.0)
    if total_kg <= 0:
        return 0

    daily_goal = float(summary.get("daily_goal") or 0.0)
    daily_avg = float(summary.get("daily_avg") or 0.0)
    monthly_target = float(summary.get("monthly_target") or 0.0)
    biggest_value = float(summary.get("biggest_value") or 0.0)
    total_days = max(int(summary.get("total_days") or 0), 1)
    logged_days = max(int(summary.get("logged_days") or 0), 0)
    logged_days_on_target = max(int(summary.get("logged_days_on_target") or 0), 0)

    score = 45.0

    if monthly_target > 0:
        monthly_ratio = total_kg / monthly_target
        if monthly_ratio > 1.0:
            score -= min(35.0, (monthly_ratio - 1.0) * 55.0)
        else:
            score += min(30.0, (1.0 - monthly_ratio) * 35.0)

    if daily_goal > 0:
        daily_ratio = daily_avg / daily_goal
        if daily_ratio > 1.0:
            score -= min(20.0, (daily_ratio - 1.0) * 25.0)
        else:
            score += min(15.0, (1.0 - daily_ratio) * 20.0)

    if logged_days > 0:
        logging_ratio = logged_days / total_days
        consistency_ratio = logged_days_on_target / logged_days
        score += min(10.0, logging_ratio * 10.0)
        score += min(10.0, consistency_ratio * 10.0)

    if biggest_value > 0:
        source_share = biggest_value / total_kg
        score -= min(10.0, max(0.0, source_share - 0.45) * 20.0)

    return int(round(max(0.0, min(100.0, score))))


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

        logged_days = len(daily_totals)
        logged_days_on_target = sum(1 for total in daily_totals.values() if total <= daily_goal)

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
            "logged_days": logged_days,
            "logged_days_on_target": logged_days_on_target,
            "total_days": today.day,
            "city": "Kathmandu",
            "sustainability_score": _calculate_sustainability_score(
                {
                    "total_co2": total_kg,
                    "daily_goal": daily_goal,
                    "daily_avg": daily_average,
                    "monthly_target": monthly_target,
                    "biggest_value": biggest_value,
                    "days_on_target": days_on_target,
                    "logged_days": logged_days,
                    "logged_days_on_target": logged_days_on_target,
                    "total_days": today.day,
                }
            ),
        }
    finally:
        cursor.close()
