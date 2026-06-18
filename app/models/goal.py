from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

# Import PyMySQL cursors to properly handle dictionary-based fetches without ORMs
import pymysql.cursors
from app.extensions import mysql

DEFAULT_DAILY_TARGET_KG = Decimal("10.0")
COUNT_EMPTY_DAYS_AS_WINS = False


def _table_exists(cursor, table_name: str) -> bool:
    cursor.execute("SHOW TABLES LIKE %s", (table_name,))
    return cursor.fetchone() is not None


def _table_columns(cursor, table_name: str) -> set[str]:
    cursor.execute(f"SHOW COLUMNS FROM `{table_name}`")
    rows = cursor.fetchall() or []
    # If using DictCursor, row is a dict. If standard cursor, row is a tuple.
    # This safely handles both cases seamlessly.
    if rows and isinstance(rows[0], dict):
        return {str(row["Field"]).lower() for row in rows}
    return {str(row[0]).lower() for row in rows}


def _goal_column(cursor) -> str | None:
    columns = _table_columns(cursor, "daily_goals") if _table_exists(cursor, "daily_goals") else set()
    for candidate in ("target_kg", "daily_limit_kg", "daily_goal_kg"):
        if candidate in columns:
            return candidate
    return None


def _coerce_day(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value[:10])
        except ValueError:
            return None
    return None


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _ensure_decimal_target(target_kg: Any) -> Decimal:
    try:
        normalized = Decimal(str(target_kg)).quantize(Decimal("0.1"))
    except (InvalidOperation, TypeError, ValueError):
        normalized = DEFAULT_DAILY_TARGET_KG
    return normalized


def _activity_map_from_table(
    cursor,
    table_name: str,
    date_expr: str,
    total_expr: str,
    user_id: int,
    extra_fields: str = "",
) -> dict[date, dict[str, float]]:
    if not _table_exists(cursor, table_name):
        return {}

    fields = [
        f"DATE({date_expr}) AS day_key",
        f"COALESCE(SUM({total_expr}), 0) AS total_kg",
        "COUNT(*) AS log_count",
    ]
    if extra_fields:
        fields.append(extra_fields)

    cursor.execute(
        f"""
        SELECT {", ".join(fields)}
        FROM `{table_name}`
        WHERE user_id = %s
        GROUP BY DATE({date_expr})
        """,
        (user_id,),
    )
    output: dict[date, dict[str, float]] = {}
    for row in cursor.fetchall() or []:
        day = _coerce_day(row.get("day_key"))
        if not day:
            continue
        output[day] = {
            "total_kg": _to_float(row.get("total_kg")),
            "log_count": _to_float(row.get("log_count")),
        }
        if "food_count" in row:
            output[day]["food_count"] = _to_float(row.get("food_count"))
        if "vegan_food_count" in row:
            output[day]["vegan_food_count"] = _to_float(row.get("vegan_food_count"))
    return output


def get_daily_activity_map(user_id: int | str) -> dict[date, dict[str, float]]:
    # FIXED: Passed DictCursor class as a positional argument
    cursor = mysql.connection.cursor(pymysql.cursors.DictCursor)
    try:
        activity_map: dict[date, dict[str, float]] = {}

        if _table_exists(cursor, "transport_logs"):
            cursor.execute(
                """
                SELECT
                    DATE(COALESCE(trip_date, `date`, DATE(COALESCE(logged_at, created_at)))) AS day_key,
                    COALESCE(SUM(co2_kg), 0) AS total_kg,
                    COUNT(*) AS log_count
                FROM transport_logs
                WHERE user_id = %s
                GROUP BY DATE(COALESCE(trip_date, `date`, DATE(COALESCE(logged_at, created_at))))
                """,
                (user_id,),
            )
            for row in cursor.fetchall() or []:
                day = _coerce_day(row.get("day_key"))
                if not day:
                    continue
                bucket = activity_map.setdefault(day, {"total_kg": 0.0, "log_count": 0.0, "food_count": 0.0, "vegan_food_count": 0.0})
                bucket["total_kg"] += _to_float(row.get("total_kg"))
                bucket["log_count"] += _to_float(row.get("log_count"))

        if _table_exists(cursor, "electricity_logs"):
            cursor.execute(
                """
                SELECT
                    DATE(logged_at) AS day_key,
                    COALESCE(SUM(co2_kg), 0) AS total_kg,
                    COUNT(*) AS log_count
                FROM electricity_logs
                WHERE user_id = %s
                GROUP BY DATE(logged_at)
                """,
                (user_id,),
            )
            for row in cursor.fetchall() or []:
                day = _coerce_day(row.get("day_key"))
                if not day:
                    continue
                bucket = activity_map.setdefault(day, {"total_kg": 0.0, "log_count": 0.0, "food_count": 0.0, "vegan_food_count": 0.0})
                bucket["total_kg"] += _to_float(row.get("total_kg"))
                bucket["log_count"] += _to_float(row.get("log_count"))

        if _table_exists(cursor, "meal_logs"):
            cursor.execute(
                """
                SELECT
                    log_date AS day_key,
                    COALESCE(SUM(total_co2), 0) AS total_kg,
                    COUNT(*) AS log_count,
                    SUM(CASE WHEN is_vegan = 1 THEN 1 ELSE 0 END) AS vegan_food_count
                FROM meal_logs
                WHERE user_id = %s
                GROUP BY log_date
                """,
                (user_id,),
            )
            for row in cursor.fetchall() or []:
                day = _coerce_day(row.get("day_key"))
                if not day:
                    continue
                bucket = activity_map.setdefault(day, {"total_kg": 0.0, "log_count": 0.0, "food_count": 0.0, "vegan_food_count": 0.0})
                bucket["total_kg"] += _to_float(row.get("total_kg"))
                bucket["log_count"] += _to_float(row.get("log_count"))
                food_count = _to_float(row.get("log_count"))
                bucket["food_count"] += food_count
                bucket["vegan_food_count"] += _to_float(row.get("vegan_food_count"))

        return activity_map
    finally:
        cursor.close()


def _calculate_streak_from_map(activity_map: dict[date, dict[str, float]], target_kg: float) -> int:
    streak = 0
    day = date.today()
    while True:
        stats = activity_map.get(day)
        has_logs = bool(stats and _to_float(stats.get("log_count")) > 0)

        if not has_logs:
            if COUNT_EMPTY_DAYS_AS_WINS:
                streak += 1
                day -= timedelta(days=1)
                continue
            break

        total_kg = _to_float(stats.get("total_kg"))
        if total_kg > target_kg:
            break

        streak += 1
        day -= timedelta(days=1)

    return streak


def get_target(user_id: int | str) -> float:
    # FIXED: Passed DictCursor class as a positional argument
    cursor = mysql.connection.cursor(pymysql.cursors.DictCursor)
    try:
        goal_col = _goal_column(cursor)
        if not goal_col:
            return float(DEFAULT_DAILY_TARGET_KG)

        cursor.execute(
            f"""
            SELECT {goal_col}
            FROM daily_goals
            WHERE user_id = %s
            LIMIT 1
            """,
            (user_id,),
        )
        row = cursor.fetchone() or {}
        return _to_float(row.get(goal_col), float(DEFAULT_DAILY_TARGET_KG))
    finally:
        cursor.close()


def set_target(user_id: int | str, target_kg: Any) -> float:
    normalized = _ensure_decimal_target(target_kg)
    # Passed DictCursor here too so metadata functions like _table_columns parse dictionaries smoothly
    cursor = mysql.connection.cursor(pymysql.cursors.DictCursor)
    try:
        goal_col = _goal_column(cursor) or "target_kg"
        columns = _table_columns(cursor, "daily_goals") if _table_exists(cursor, "daily_goals") else set()
        update_parts = [f"{goal_col} = VALUES({goal_col})"]
        if "updated_at" in columns:
            update_parts.append("updated_at = CURRENT_TIMESTAMP")
        cursor.execute(
            f"""
            INSERT INTO daily_goals (user_id, {goal_col})
            VALUES (%s, %s)
            ON DUPLICATE KEY UPDATE
                {", ".join(update_parts)}
            """,
            (user_id, normalized),
        )
        mysql.connection.commit()
        return float(normalized)
    except Exception:
        mysql.connection.rollback()
        raise
    finally:
        cursor.close()


def get_daily_total(user_id: int | str, day: date) -> float:
    activity_map = get_daily_activity_map(user_id)
    stats = activity_map.get(day)
    return round(_to_float(stats.get("total_kg")) if stats else 0.0, 1)


def get_streak(user_id: int | str) -> int:
    target_kg = get_target(user_id)
    activity_map = get_daily_activity_map(user_id)
    return _calculate_streak_from_map(activity_map, target_kg)


def has_any_logs(user_id: int | str) -> bool:
    activity_map = get_daily_activity_map(user_id)
    return any(_to_float(stats.get("log_count")) > 0 for stats in activity_map.values())


def get_badges(user_id: int | str) -> list[dict[str, Any]]:
    # FIXED: Passed DictCursor class as a positional argument
    cursor = mysql.connection.cursor(pymysql.cursors.DictCursor)
    try:
        if not _table_exists(cursor, "user_badges"):
            return []
        cursor.execute(
            """
            SELECT badge_code, earned_at
            FROM user_badges
            WHERE user_id = %s
            ORDER BY earned_at ASC, id ASC
            """,
            (user_id,),
        )
        return cursor.fetchall() or []
    finally:
        cursor.close()


def award_badge(user_id: int | str, badge_code: str) -> bool:
    cursor = mysql.connection.cursor()
    try:
        cursor.execute(
            """
            INSERT IGNORE INTO user_badges (user_id, badge_code)
            VALUES (%s, %s)
            """,
            (user_id, badge_code),
        )
        mysql.connection.commit()
        return cursor.rowcount > 0
    except Exception:
        mysql.connection.rollback()
        raise
    finally:
        cursor.close()

