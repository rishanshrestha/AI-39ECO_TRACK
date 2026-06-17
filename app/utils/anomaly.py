from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

import numpy as np
from mysql.connector import Error as MySQLError

from app.utils.extensions import get_db_connection


MIN_DAYS_REQUIRED = 7
LOOKBACK_DAYS = 30
ANOMALY_THRESHOLD = 2.0


def _as_iso_date(value: Any) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value or "")


def _to_float(value: Any) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _normalize_category(value: Any) -> str:
    category = str(value or "").strip().lower()
    if category in {"transport", "electricity", "food", "other"}:
        return category
    return "other"


def _table_exists(cursor, table_name: str) -> bool:
    cursor.execute("SHOW TABLES LIKE %s", (table_name,))
    return cursor.fetchone() is not None


def _table_columns(cursor, table_name: str) -> set[str]:
    cursor.execute(f"SHOW COLUMNS FROM {table_name}")
    return {str(row.get("Field") or "").lower() for row in (cursor.fetchall() or [])}


def _date_expression(columns: set[str], candidates: tuple[str, ...]) -> str | None:
    for candidate in candidates:
        if candidate in columns:
            return candidate if candidate in {"activity_date", "trip_date"} else f"DATE({candidate})"
    return None


def _bucket_for_day(day_buckets: dict[str, dict[str, Any]], day: str) -> dict[str, Any]:
    return day_buckets.setdefault(
        day,
        {
            "date": day,
            "transport_kg": 0.0,
            "electricity_kg": 0.0,
            "food_kg": 0.0,
            "other_kg": 0.0,
        },
    )


def _add_amount(day_buckets: dict[str, dict[str, Any]], day: str, category: str, amount: float) -> None:
    bucket = _bucket_for_day(day_buckets, day)
    bucket[f"{category}_kg"] = round(float(bucket.get(f"{category}_kg", 0.0)) + float(amount), 4)


def _fetch_live_rows(cursor, user_id: int) -> list[dict[str, Any]]:
    cutoff_date = date.today() - timedelta(days=LOOKBACK_DAYS - 1)
    day_buckets: dict[str, dict[str, Any]] = {}
    has_transport_logs = _table_exists(cursor, "transport_logs")
    has_electricity_logs = _table_exists(cursor, "electricity_logs")
    has_user_activity = _table_exists(cursor, "user_activity")

    if has_transport_logs:
        columns = _table_columns(cursor, "transport_logs")
        date_expr = _date_expression(columns, ("trip_date", "date", "logged_at", "created_at"))
        if date_expr:
            cursor.execute(
                f"""
                SELECT {date_expr} AS activity_day, COALESCE(SUM(co2_kg), 0) AS total
                FROM transport_logs
                WHERE user_id = %s
                  AND {date_expr} >= %s
                GROUP BY {date_expr}
                ORDER BY {date_expr} ASC
                """,
                (user_id, cutoff_date),
            )
            for row in cursor.fetchall() or []:
                day = _as_iso_date(row.get("activity_day"))
                if day:
                    _add_amount(day_buckets, day, "transport", _to_float(row.get("total")))

    if has_electricity_logs:
        columns = _table_columns(cursor, "electricity_logs")
        date_expr = _date_expression(columns, ("logged_at", "created_at"))
        if date_expr:
            cursor.execute(
                f"""
                SELECT {date_expr} AS activity_day, COALESCE(SUM(co2_kg), 0) AS total
                FROM electricity_logs
                WHERE user_id = %s
                  AND {date_expr} >= %s
                GROUP BY {date_expr}
                ORDER BY {date_expr} ASC
                """,
                (user_id, cutoff_date),
            )
            for row in cursor.fetchall() or []:
                day = _as_iso_date(row.get("activity_day"))
                if day:
                    _add_amount(day_buckets, day, "electricity", _to_float(row.get("total")))

    if has_user_activity:
        columns = _table_columns(cursor, "user_activity")
        date_expr = _date_expression(columns, ("activity_date", "created_at"))
        if date_expr and "category" in columns:
            cursor.execute(
                f"""
                SELECT
                    {date_expr} AS activity_day,
                    LOWER(COALESCE(category, '')) AS category,
                    COALESCE(SUM(co2_kg), 0) AS total
                FROM user_activity
                WHERE user_id = %s
                  AND {date_expr} >= %s
                GROUP BY {date_expr}, LOWER(COALESCE(category, ''))
                ORDER BY {date_expr} ASC
                """,
                (user_id, cutoff_date),
            )
            for row in cursor.fetchall() or []:
                day = _as_iso_date(row.get("activity_day"))
                if not day:
                    continue
                category = _normalize_category(row.get("category"))
                if category == "transport" and has_transport_logs:
                    continue
                if category == "electricity" and has_electricity_logs:
                    continue
                _add_amount(day_buckets, day, category, _to_float(row.get("total")))

    return sorted(day_buckets.values(), key=lambda row: row["date"])


def _fetch_cached_rows(cursor, user_id: int) -> list[dict[str, Any]]:
    cutoff_date = date.today() - timedelta(days=LOOKBACK_DAYS - 1)

    if _table_exists(cursor, "daily_emissions"):
        cursor.execute(
            """
            SELECT
                `date`,
                COALESCE(transport_kg, 0) AS transport_kg,
                COALESCE(electricity_kg, 0) AS electricity_kg,
                COALESCE(food_kg, 0) AS food_kg,
                COALESCE(other_kg, 0) AS other_kg
            FROM daily_emissions
            WHERE user_id = %s
              AND `date` >= %s
            ORDER BY `date` ASC
            """,
            (user_id, cutoff_date),
        )
        return [
            {
                "date": _as_iso_date(row.get("date")),
                "transport_kg": _to_float(row.get("transport_kg")),
                "electricity_kg": _to_float(row.get("electricity_kg")),
                "food_kg": _to_float(row.get("food_kg")),
                "other_kg": _to_float(row.get("other_kg")),
            }
            for row in (cursor.fetchall() or [])
            if _as_iso_date(row.get("date"))
        ]

    if _table_exists(cursor, "emission_logs"):
        columns = _table_columns(cursor, "emission_logs")
        date_expr = _date_expression(columns, ("log_date", "date", "logged_at", "created_at"))
        if date_expr:
            select_parts = [
                f"{date_expr} AS date",
                "COALESCE(SUM(transport_kg), 0) AS transport_kg" if "transport_kg" in columns else "0 AS transport_kg",
                "COALESCE(SUM(electricity_kg), 0) AS electricity_kg" if "electricity_kg" in columns else "0 AS electricity_kg",
                "COALESCE(SUM(food_kg), 0) AS food_kg" if "food_kg" in columns else "0 AS food_kg",
                "COALESCE(SUM(other_kg), 0) AS other_kg" if "other_kg" in columns else "0 AS other_kg",
            ]
            cursor.execute(
                f"""
                SELECT {", ".join(select_parts)}
                FROM emission_logs
                WHERE user_id = %s
                  AND {date_expr} >= %s
                GROUP BY {date_expr}
                ORDER BY {date_expr} ASC
                """,
                (user_id, cutoff_date),
            )
            return [
                {
                    "date": _as_iso_date(row.get("date")),
                    "transport_kg": _to_float(row.get("transport_kg")),
                    "electricity_kg": _to_float(row.get("electricity_kg")),
                    "food_kg": _to_float(row.get("food_kg")),
                    "other_kg": _to_float(row.get("other_kg")),
                }
                for row in (cursor.fetchall() or [])
                if _as_iso_date(row.get("date"))
            ]

    return []


def _ensure_anomaly_table(cursor) -> None:
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS anomaly_logs (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT NOT NULL,
            anomaly_date DATE NOT NULL,
            total_kg FLOAT NOT NULL,
            z_score FLOAT NOT NULL,
            severity VARCHAR(20) NOT NULL,
            category VARCHAR(50),
            detected_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            UNIQUE KEY uq_anomaly_user_date (user_id, anomaly_date)
        )
        """
    )


def _dominant_category(row: dict[str, Any]) -> str:
    values = {
        "transport": _to_float(row.get("transport_kg")),
        "electricity": _to_float(row.get("electricity_kg")),
        "food": _to_float(row.get("food_kg")),
        "other": _to_float(row.get("other_kg")),
    }
    return max(values.items(), key=lambda item: item[1])[0]


def _summary_from_anomalies(anomalies: list[dict[str, Any]]) -> dict[str, Any]:
    high_count = sum(1 for row in anomalies if str(row.get("severity") or "").lower() == "high")
    medium_count = sum(1 for row in anomalies if str(row.get("severity") or "").lower() == "medium")
    return {
        "total": len(anomalies),
        "high_count": high_count,
        "medium_count": medium_count,
    }


def _severity_from_z_score(z_score: float) -> str:
    return "high" if abs(z_score) > 3.0 else "medium"


def _persist_anomalies(cursor, user_id: int, anomalies: list[dict[str, Any]]) -> None:
    _ensure_anomaly_table(cursor)
    cursor.execute("DELETE FROM anomaly_logs WHERE user_id = %s", (user_id,))
    if not anomalies:
        return
    cursor.executemany(
        """
        INSERT IGNORE INTO anomaly_logs
            (user_id, anomaly_date, total_kg, z_score, severity, category)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        [
            (
                user_id,
                anomaly["date"],
                anomaly["total_kg"],
                anomaly["z_score"],
                anomaly["severity"],
                anomaly["category"],
            )
            for anomaly in anomalies
        ],
    )


def _fetch_recent_rows(cursor, user_id: int) -> tuple[list[dict[str, Any]], str]:
    live_rows = _fetch_live_rows(cursor, user_id)
    if live_rows:
        return live_rows, "Live source tables"

    cached_rows = _fetch_cached_rows(cursor, user_id)
    if cached_rows:
        return cached_rows, "Cached daily emissions"

    return [], "No activity source"


def get_anomalies(user_id: int) -> dict[str, Any]:
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        _ensure_anomaly_table(cursor)

        rows, source_label = _fetch_recent_rows(cursor, user_id)
        current_days = len(rows)
        if current_days < MIN_DAYS_REQUIRED:
            chart_data = [
                {
                    "date": row["date"],
                    "total_kg": round(
                        _to_float(row.get("transport_kg"))
                        + _to_float(row.get("electricity_kg"))
                        + _to_float(row.get("food_kg"))
                        + _to_float(row.get("other_kg")),
                        4,
                    ),
                    "z_score": None,
                    "is_anomaly": False,
                }
                for row in rows
            ]
            return {
                "status": "partial_data" if current_days > 0 else "insufficient_data",
                "min_days": MIN_DAYS_REQUIRED,
                "current_days": current_days,
                "anomaly_count": 0,
                "anomalies": [],
                "mean_kg": 0.0,
                "std_kg": 0.0,
                "upper_threshold": 0.0,
                "lower_threshold": 0.0,
                "chart_data": chart_data,
                "source_label": source_label,
            }

        totals = np.array(
            [
                _to_float(row.get("transport_kg"))
                + _to_float(row.get("electricity_kg"))
                + _to_float(row.get("food_kg"))
                + _to_float(row.get("other_kg"))
                for row in rows
            ],
            dtype=float,
        )

        mean_kg = float(np.mean(totals)) if totals.size else 0.0
        std_kg = float(np.std(totals)) if totals.size else 0.0
        chart_data: list[dict[str, Any]] = []
        anomalies: list[dict[str, Any]] = []

        if std_kg == 0:
            for row, total_kg in zip(rows, totals.tolist()):
                chart_data.append(
                    {
                        "date": row["date"],
                        "total_kg": round(float(total_kg), 4),
                        "z_score": 0.0,
                        "is_anomaly": False,
                    }
                )
            cursor.execute("DELETE FROM anomaly_logs WHERE user_id = %s", (user_id,))
            conn.commit()
            return {
                "status": "ok",
                "total_days_analyzed": current_days,
                "anomaly_count": 0,
                "anomalies": [],
                "mean_kg": round(mean_kg, 4),
                "std_kg": 0.0,
                "upper_threshold": round(mean_kg, 4),
                "lower_threshold": round(mean_kg, 4),
                "chart_data": chart_data,
                "source_label": source_label,
            }

        upper_threshold = mean_kg + (ANOMALY_THRESHOLD * std_kg)
        lower_threshold = mean_kg - (ANOMALY_THRESHOLD * std_kg)

        for row, total_kg in zip(rows, totals.tolist()):
            z_score = float((total_kg - mean_kg) / std_kg)
            is_anomaly = abs(z_score) > ANOMALY_THRESHOLD
            chart_data.append(
                {
                    "date": row["date"],
                    "total_kg": round(float(total_kg), 4),
                    "z_score": round(z_score, 4),
                    "is_anomaly": is_anomaly,
                }
            )
            if is_anomaly:
                anomalies.append(
                    {
                        "date": row["date"],
                        "total_kg": round(float(total_kg), 4),
                        "z_score": round(z_score, 4),
                        "severity": _severity_from_z_score(z_score),
                        "category": _dominant_category(row),
                    }
                )

        _persist_anomalies(cursor, user_id, anomalies)
        conn.commit()

        return {
            "status": "ok",
            "total_days_analyzed": current_days,
            "anomaly_count": len(anomalies),
            "anomalies": anomalies,
            "mean_kg": round(mean_kg, 4),
            "std_kg": round(std_kg, 4),
            "upper_threshold": round(upper_threshold, 4),
            "lower_threshold": round(lower_threshold, 4),
            "chart_data": chart_data,
            "source_label": source_label,
        }
    except MySQLError:
        if conn is not None:
            conn.rollback()
        raise
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


def get_anomaly_summary(user_id: int) -> dict[str, Any]:
    try:
        result = get_anomalies(user_id)
        summary = _summary_from_anomalies(list(result.get("anomalies", [])))
        conn = None
        cursor = None
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        try:
            _ensure_anomaly_table(cursor)
            cursor.execute(
                """
                SELECT MAX(detected_at) AS last_detected
                FROM anomaly_logs
                WHERE user_id = %s
                """,
                (user_id,),
            )
            row = cursor.fetchone() or {}
            last_detected = row.get("last_detected")
            if isinstance(last_detected, datetime):
                summary["last_detected"] = last_detected.isoformat(sep=" ", timespec="seconds")
            elif isinstance(last_detected, date):
                summary["last_detected"] = last_detected.isoformat()
            else:
                summary["last_detected"] = None
        finally:
            if cursor is not None:
                cursor.close()
            if conn is not None:
                conn.close()
        return summary
    except MySQLError:
        return {
            "total": 0,
            "high_count": 0,
            "medium_count": 0,
            "last_detected": None,
        }


def build_anomaly_page_context(user_id: int) -> dict[str, Any]:
    result = get_anomalies(user_id)
    summary = _summary_from_anomalies(list(result.get("anomalies", [])))
    if result.get("status") == "insufficient_data":
        current_days = int(result.get("current_days") or 0)
        return {
            "today": date.today().isoformat(),
            "no_data": True,
            "days_needed": max(0, MIN_DAYS_REQUIRED - current_days),
            "anomaly_data": result,
            "anomaly_summary": summary,
            "source_label": result.get("source_label", "Live source tables"),
        }

    anomalies = [
        {**row, "date": _as_iso_date(row.get("date"))}
        for row in result.get("anomalies", [])
    ]
    chart_data = [
        {**row, "date": _as_iso_date(row.get("date"))}
        for row in result.get("chart_data", [])
    ]
    return {
        "today": date.today().isoformat(),
        "no_data": False,
        "days_needed": 0,
        "anomaly_data": {
            **result,
            "anomalies": anomalies,
            "chart_data": chart_data,
        },
        "anomaly_summary": summary,
        "source_label": result.get("source_label", "Live source tables"),
    }
