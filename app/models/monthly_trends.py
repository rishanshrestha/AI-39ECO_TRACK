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
        cursor.execute("SHOW COLUMNS FROM emission_logs")
        emission_columns = {str(row["Field"]).lower() for row in (cursor.fetchall() or [])}

        def parse_missing_column(exc: OperationalError) -> tuple[str | None, str | None]:
            message = str(exc)
            marker = "Unknown column '"
            if marker not in message:
                return None, None
            fragment = message.split(marker, 1)[1].split("'", 1)[0]
            if "." in fragment:
                table_alias, column = fragment.split(".", 1)
                return table_alias, column
            return None, fragment

        def compute_exprs(columns: set[str]):
            date_col = "log_date" if "log_date" in columns else "date" if "date" in columns else None
            if not date_col:
                return None
            transport_col = "transport_kg" if "transport_kg" in columns else None
            food_col = "food_kg" if "food_kg" in columns else None
            electricity_col = "electricity_kg" if "electricity_kg" in columns else None
            total_col = "total_kg" if "total_kg" in columns else None

            transport_expr = f"ROUND(SUM(e.{transport_col}),2)" if transport_col else "0"
            food_expr = f"ROUND(SUM(e.{food_col}),2)" if food_col else "0"
            electricity_expr = f"ROUND(SUM(e.{electricity_col}),2)" if electricity_col else "0"
            if total_col:
                total_expr = f"ROUND(SUM(e.{total_col}),2)"
            else:
                total_parts = [f"SUM(e.{col})" for col in (transport_col, food_col, electricity_col) if col]
                total_expr = f"ROUND({ ' + '.join(total_parts) },2)" if total_parts else "0"

            return date_col, transport_expr, food_expr, electricity_expr, total_expr

        exprs = compute_exprs(emission_columns)
        if not exprs:
            return
        date_column, transport_expr, food_expr, electricity_expr, total_expr = exprs

        def run_insert(goal_expr: str) -> None:
            cursor.execute(
                f"""
                INSERT INTO monthly_summaries (user_id, year, month, transport_kg, food_kg, electricity_kg, total_kg, goal_kg)
                SELECT e.user_id, YEAR(e.{date_column}), MONTH(e.{date_column}),
                       {transport_expr}, {food_expr},
                       {electricity_expr}, {total_expr},
                       {goal_expr}
                FROM emission_logs e JOIN users u ON u.id = e.user_id
                WHERE e.user_id = %s AND YEAR(e.{date_column}) = %s AND MONTH(e.{date_column}) = %s
                GROUP BY e.user_id, YEAR(e.{date_column}), MONTH(e.{date_column})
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

        def execute_with_goal(goal_expr: str) -> bool:
            nonlocal date_column, transport_expr, food_expr, electricity_expr, total_expr
            for _ in range(2):
                try:
                    run_insert(goal_expr)
                    return True
                except OperationalError as exc:
                    if not (exc.args and exc.args[0] == 1054):
                        raise
                    table_alias, missing = parse_missing_column(exc)
                    if table_alias == "u" and missing == "monthly_goal_kg":
                        return False
                    if table_alias == "e" and missing and missing in emission_columns:
                        emission_columns.discard(missing)
                        exprs_retry = compute_exprs(emission_columns)
                        if not exprs_retry:
                            return True
                        date_column, transport_expr, food_expr, electricity_expr, total_expr = exprs_retry
                        continue
                    raise
            return False

        if not execute_with_goal("COALESCE(u.monthly_goal_kg, 270)"):
            execute_with_goal("270")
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
