"""Monthly trends data access helpers."""
from __future__ import annotations

import calendar
from datetime import date, datetime

from pymysql.err import OperationalError

from app.extensions import mysql


def create_cursor():
    return mysql.connection.cursor()


def refresh_monthly_summary(user_id, year, month) -> None:
    cursor = create_cursor()
    try:
        try:
            cursor.execute(
                """
                INSERT INTO monthly_summaries (user_id, year, month, transport_kg, food_kg, electricity_kg, total_kg, goal_kg)
                SELECT e.user_id, YEAR(e.log_date), MONTH(e.log_date),
                       ROUND(SUM(e.transport_kg),2), ROUND(SUM(e.food_kg),2),
                       ROUND(SUM(e.electricity_kg),2), ROUND(SUM(e.total_kg),2),
                       COALESCE(u.monthly_goal_kg, 270)
                FROM emission_logs e JOIN users u ON u.id = e.user_id
                WHERE e.user_id = %s AND YEAR(e.log_date) = %s AND MONTH(e.log_date) = %s
                GROUP BY e.user_id, YEAR(e.log_date), MONTH(e.log_date)
                ON DUPLICATE KEY UPDATE
                    transport_kg = VALUES(transport_kg),
                    food_kg = VALUES(food_kg),
                    electricity_kg = VALUES(electricity_kg),
                    total_kg = VALUES(total_kg),
                    goal_kg = VALUES(goal_kg),
                    updated_at = NOW()
                """,
                (user_id, year, month),
            )
        except OperationalError as exc:
            if not (exc.args and exc.args[0] == 1054):
                raise
            cursor.execute(
                """
                INSERT INTO monthly_summaries (user_id, year, month, transport_kg, food_kg, electricity_kg, total_kg, goal_kg)
                SELECT e.user_id, YEAR(e.log_date), MONTH(e.log_date),
                       ROUND(SUM(e.transport_kg),2), ROUND(SUM(e.food_kg),2),
                       ROUND(SUM(e.electricity_kg),2), ROUND(SUM(e.total_kg),2),
                       270
                FROM emission_logs e JOIN users u ON u.id = e.user_id
                WHERE e.user_id = %s AND YEAR(e.log_date) = %s AND MONTH(e.log_date) = %s
                GROUP BY e.user_id, YEAR(e.log_date), MONTH(e.log_date)
                ON DUPLICATE KEY UPDATE
                    transport_kg = VALUES(transport_kg),
                    food_kg = VALUES(food_kg),
                    electricity_kg = VALUES(electricity_kg),
                    total_kg = VALUES(total_kg),
                    goal_kg = VALUES(goal_kg),
                    updated_at = NOW()
                """,
                (user_id, year, month),
            )
        mysql.connection.commit()
    finally:
        cursor.close()


def get_monthly_summaries(user_id, limit=6):
    cursor = create_cursor()
    try:
        cursor.execute(
            """
            SELECT year, month, transport_kg, food_kg, electricity_kg, total_kg, goal_kg
            FROM (
                SELECT year, month, transport_kg, food_kg, electricity_kg, total_kg, goal_kg
                FROM monthly_summaries
                WHERE user_id = %s
                ORDER BY year DESC, month DESC
                LIMIT %s
            ) recent
            ORDER BY year ASC, month ASC
            """,
            (user_id, int(limit)),
        )
        rows = cursor.fetchall() or []
    finally:
        cursor.close()

    output = []
    for row in rows:
        item = dict(row)
        item["transport_kg"] = float(item.get("transport_kg") or 0)
        item["food_kg"] = float(item.get("food_kg") or 0)
        item["electricity_kg"] = float(item.get("electricity_kg") or 0)
        item["total_kg"] = float(item.get("total_kg") or 0)
        item["goal_kg"] = float(item.get("goal_kg") or 0)
        item["month_label"] = calendar.month_abbr[int(item["month"])]
        output.append(item)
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
        cursor.execute(
            """
            INSERT INTO emission_logs (user_id, log_date, transport_kg, food_kg, electricity_kg)
            SELECT
                %s AS user_id,
                %s AS log_date,
                COALESCE((
                    SELECT ROUND(SUM(co2_kg), 2)
                    FROM transport_logs
                    WHERE user_id = %s AND date = %s
                ), 0) AS transport_kg,
                COALESCE((
                    SELECT ROUND(SUM(co2_kg), 2)
                    FROM user_activity
                    WHERE user_id = %s AND activity_date = %s AND LOWER(category) = 'food'
                ), 0) AS food_kg,
                COALESCE((
                    SELECT ROUND(SUM(co2_kg), 2)
                    FROM user_activity
                    WHERE user_id = %s AND activity_date = %s AND LOWER(category) = 'electricity'
                ), 0) AS electricity_kg
            ON DUPLICATE KEY UPDATE
                transport_kg = VALUES(transport_kg),
                food_kg = VALUES(food_kg),
                electricity_kg = VALUES(electricity_kg)
            """,
            (
                user_id,
                parsed_log_date,
                user_id,
                parsed_log_date,
                user_id,
                parsed_log_date,
                user_id,
                parsed_log_date,
            ),
        )
        mysql.connection.commit()
    finally:
        cursor.close()

    refresh_monthly_summary(user_id, parsed_log_date.year, parsed_log_date.month)
