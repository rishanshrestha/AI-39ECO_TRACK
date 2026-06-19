"""Raw MySQL query helpers for the simulator feature."""
from __future__ import annotations

from datetime import date
from typing import Any

import pymysql
from pymysql.cursors import DictCursor

from app.config import Config


DIET_OPTIONS = [
    {"id": 0, "key": "meat_heavy", "label": "Meat-heavy"},
    {"id": 1, "key": "omnivore", "label": "Omnivore"},
    {"id": 2, "key": "vegetarian", "label": "Vegetarian"},
    {"id": 3, "key": "vegan", "label": "Vegan"},
]

DEFAULT_FACTORS: dict[str, Any] = {
    "transport_car_use_reduction_pct_per_slider_pct": 0.75,
    "transport_transit_day_reduction_pct": 5.0,
    "electricity_green_mix_reduction_pct_per_slider_pct": 0.80,
    "diet_profiles": {
        0: {"id": 0, "key": "meat_heavy", "label": "Meat-heavy", "reduction_pct": 0.0},
        1: {"id": 1, "key": "omnivore", "label": "Omnivore", "reduction_pct": 20.0},
        2: {"id": 2, "key": "vegetarian", "label": "Vegetarian", "reduction_pct": 45.0},
        3: {"id": 3, "key": "vegan", "label": "Vegan", "reduction_pct": 70.0},
    },
    "diet_options": DIET_OPTIONS,
    "trees_absorbed_per_year": 21.0,
    "fuel_cost_per_km": 0.12,
    "car_co2_per_km": 0.192,
}


def _connect():
    return pymysql.connect(
        host=Config.MYSQL_HOST,
        user=Config.MYSQL_USER,
        password=Config.MYSQL_PASSWORD,
        database=Config.MYSQL_DB,
        port=int(getattr(Config, "MYSQL_PORT", 3306)),
        cursorclass=DictCursor,
        autocommit=True,
    )


def _table_exists(cursor, table_name: str) -> bool:
    cursor.execute("SHOW TABLES LIKE %s", (table_name,))
    return cursor.fetchone() is not None


def _table_columns(cursor, table_name: str) -> set[str]:
    cursor.execute(f"SHOW COLUMNS FROM `{table_name}`")
    return {str(row.get("Field") or "").lower() for row in (cursor.fetchall() or [])}


def _normalize_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value if value not in (None, "") else default)
    except (TypeError, ValueError):
        return float(default)


def _normalize_date(value: Any) -> str:
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, str) and value:
        return value
    return date.today().isoformat()


def _fetch_single_row(cursor, query: str, params: tuple[Any, ...]) -> dict[str, Any] | None:
    cursor.execute(query, params)
    row = cursor.fetchone()
    return row if isinstance(row, dict) else None


def get_emission_factors() -> dict[str, Any]:
    """Load simulator constants from MySQL and return a plain dict."""
    conn = _connect()
    cursor = conn.cursor()
    try:
        if not _table_exists(cursor, "emission_factors"):
            return DEFAULT_FACTORS.copy()

        cursor.execute(
            """
            SELECT factor_key, factor_group, label, step_index, factor_value, unit, notes
            FROM emission_factors
            WHERE is_active = 1
            ORDER BY factor_group, COALESCE(step_index, 0), factor_key
            """
        )
        rows = cursor.fetchall() or []

        factors: dict[str, Any] = {
            "diet_options": DIET_OPTIONS,
            "diet_profiles": {},
        }

        for row in rows:
            key = str(row.get("factor_key") or "").strip()
            group = str(row.get("factor_group") or "").strip().lower()
            value = _normalize_float(row.get("factor_value"))
            step_index = row.get("step_index")
            if group == "diet":
                profile_id = int(step_index or 0)
                factors["diet_profiles"][profile_id] = {
                    "id": profile_id,
                    "key": key,
                    "label": str(row.get("label") or key.replace("_", " ").title()),
                    "reduction_pct": value,
                    "unit": str(row.get("unit") or "percent"),
                    "notes": row.get("notes"),
                }
            else:
                factors[key] = value

        for option in DIET_OPTIONS:
            factors["diet_profiles"].setdefault(
                option["id"],
                {
                    "id": option["id"],
                    "key": option["key"],
                    "label": option["label"],
                    "reduction_pct": DEFAULT_FACTORS["diet_profiles"][option["id"]]["reduction_pct"],
                    "unit": "percent",
                    "notes": None,
                },
            )

        for key, value in DEFAULT_FACTORS.items():
            factors.setdefault(key, value)

        return factors
    finally:
        cursor.close()
        conn.close()


def get_baseline_emissions(user_id: int) -> dict[str, Any]:
    """Return the latest daily emissions snapshot for the simulator page."""
    conn = _connect()
    cursor = conn.cursor()
    try:
        baseline: dict[str, Any] | None = None

        if _table_exists(cursor, "daily_emissions"):
            baseline = _fetch_single_row(
                cursor,
                """
                SELECT
                    log_date,
                    COALESCE(transport_kg, 0) AS transport_kg,
                    COALESCE(electricity_kg, 0) AS electricity_kg,
                    COALESCE(food_kg, 0) AS food_kg,
                    GREATEST(
                        COALESCE(total_kg, 0)
                        - COALESCE(transport_kg, 0)
                        - COALESCE(electricity_kg, 0)
                        - COALESCE(food_kg, 0),
                        0
                    ) AS other_kg,
                    COALESCE(total_kg, 0) AS total_kg,
                    COALESCE(goal_kg, 270) / 30 AS goal_kg,
                    'daily_emissions' AS source_table
                FROM daily_emissions
                WHERE user_id = %s
                ORDER BY log_date DESC, id DESC
                LIMIT 1
                """,
                (user_id,),
            )

        if baseline is None and _table_exists(cursor, "emission_logs"):
            baseline = _fetch_single_row(
                cursor,
                """
                SELECT
                    log_date,
                    COALESCE(transport_kg, 0) AS transport_kg,
                    COALESCE(electricity_kg, 0) AS electricity_kg,
                    COALESCE(food_kg, 0) AS food_kg,
                    GREATEST(
                        COALESCE(total_kg, 0)
                        - COALESCE(transport_kg, 0)
                        - COALESCE(electricity_kg, 0)
                        - COALESCE(food_kg, 0),
                        0
                    ) AS other_kg,
                    COALESCE(total_kg, 0) AS total_kg,
                    270 / 30 AS goal_kg,
                    'emission_logs' AS source_table
                FROM emission_logs
                WHERE user_id = %s
                ORDER BY log_date DESC, id DESC
                LIMIT 1
                """,
                (user_id,),
            )

        if baseline is None:
            return {
                "log_date": date.today().isoformat(),
                "transport_kg": 0.0,
                "electricity_kg": 0.0,
                "food_kg": 0.0,
                "other_kg": 0.0,
                "total_kg": 0.0,
                "goal_kg": 9.0,
                "source_table": None,
            }

        transport = _normalize_float(baseline.get("transport_kg"))
        electricity = _normalize_float(baseline.get("electricity_kg"))
        food = _normalize_float(baseline.get("food_kg"))
        other = baseline.get("other_kg")
        total = _normalize_float(
            baseline.get("total_kg"),
            transport + electricity + food + _normalize_float(other),
        )
        if other in (None, ""):
            other = max(0.0, total - transport - electricity - food)

        return {
            "log_date": _normalize_date(baseline.get("log_date")),
            "transport_kg": round(transport, 4),
            "electricity_kg": round(electricity, 4),
            "food_kg": round(food, 4),
            "other_kg": round(_normalize_float(other), 4),
            "total_kg": round(total, 4),
            "goal_kg": round(_normalize_float(baseline.get("goal_kg"), 9.0), 4),
            "source_table": baseline.get("source_table"),
        }
    finally:
        cursor.close()
        conn.close()


def get_user_daily_goal(user_id: int) -> float:
    """Return a daily goal used to normalize sustainability score calculations."""
    conn = _connect()
    cursor = conn.cursor()
    try:
        if _table_exists(cursor, "daily_emissions"):
            cursor.execute(
                """
                SELECT COALESCE(goal_kg, 270) / 30 AS goal_kg
                FROM daily_emissions
                WHERE user_id = %s
                ORDER BY log_date DESC, id DESC
                LIMIT 1
                """,
                (user_id,),
            )
            row = cursor.fetchone()
            if row and row.get("goal_kg") is not None:
                return _normalize_float(row.get("goal_kg"), 9.0)

        if _table_exists(cursor, "user_goals"):
            columns = _table_columns(cursor, "user_goals")
            goal_column = "monthly_goal_kg" if "monthly_goal_kg" in columns else None
            if goal_column:
                cursor.execute(
                    f"SELECT COALESCE({goal_column}, 270) AS goal_kg FROM user_goals WHERE user_id = %s LIMIT 1",
                    (user_id,),
                )
                row = cursor.fetchone()
                if row and row.get("goal_kg") is not None:
                    return _normalize_float(row.get("goal_kg"), 270.0) / 30.0

        if _table_exists(cursor, "users"):
            columns = _table_columns(cursor, "users")
            if "monthly_goal_kg" in columns:
                cursor.execute(
                    """
                    SELECT COALESCE(monthly_goal_kg / 30, 10) AS goal_kg
                    FROM users
                    WHERE id = %s
                    LIMIT 1
                    """,
                    (user_id,),
                )
                row = cursor.fetchone()
                if row and row.get("goal_kg") is not None:
                    return _normalize_float(row.get("goal_kg"), 10.0)

        return 10.0
    finally:
        cursor.close()
        conn.close()


def _score_from_total(total_kg: float, daily_goal_kg: float) -> float:
    goal = daily_goal_kg if daily_goal_kg > 0 else 10.0
    score = 100.0 - ((float(total_kg) / goal) * 20.0)
    return round(max(0.0, min(100.0, score)), 1)


def get_current_sustainability_score(user_id: int) -> dict[str, Any]:
    """Return the current score and the goal used to calculate it."""
    baseline = get_baseline_emissions(user_id)
    daily_goal = get_user_daily_goal(user_id)
    stored_score: float | None = None
    score_source = "calculated"

    conn = _connect()
    cursor = conn.cursor()
    try:
        if _table_exists(cursor, "users"):
            columns = _table_columns(cursor, "users")
            if "sustainability_score" in columns:
                cursor.execute(
                    "SELECT sustainability_score FROM users WHERE id = %s LIMIT 1",
                    (user_id,),
                )
                row = cursor.fetchone()
                if row and row.get("sustainability_score") not in (None, ""):
                    stored_score = _normalize_float(row.get("sustainability_score"), 0.0)
                    score_source = "users.sustainability_score"
    finally:
        cursor.close()
        conn.close()

    calculated_score = _score_from_total(_normalize_float(baseline.get("total_kg")), daily_goal)
    score = stored_score if stored_score is not None else calculated_score
    return {
        "score": round(score, 1),
        "daily_goal_kg": round(daily_goal, 2),
        "baseline_total_kg": round(_normalize_float(baseline.get("total_kg")), 2),
        "log_date": baseline.get("log_date"),
        "source": score_source,
    }


# Backwards-compatible alias for existing imports.
def get_user_baseline_emissions(user_id: int) -> dict[str, Any]:
    return get_baseline_emissions(user_id)
