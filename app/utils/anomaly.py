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


def _fetch_user_activity_rows(cursor, user_id: int) -> list[dict[str, Any]]:
    cutoff_date = date.today() - timedelta(days=LOOKBACK_DAYS - 1)
    cursor.execute(
        """
        SELECT
            COALESCE(activity_date, DATE(created_at)) AS activity_day,
            COALESCE(category, '') AS category,
            COALESCE(co2_kg, 0) AS co2_kg
        FROM user_activity
        WHERE user_id = %s
          AND COALESCE(activity_date, DATE(created_at)) >= %s
        ORDER BY COALESCE(activity_date, DATE(created_at)) ASC, id ASC
        """,
        (user_id, cutoff_date),
    )
    rows = list(cursor.fetchall() or [])
    grouped: dict[str, dict[str, Any]] = {}
    for row in rows:
        day = _as_iso_date(row.get("activity_day"))
        if not day:
            continue
        bucket = grouped.setdefault(
            day,
            {
                "date": day,
                "transport_kg": 0.0,
                "electricity_kg": 0.0,
                "food_kg": 0.0,
                "other_kg": 0.0,
            },
        )
        category = _normalize_category(row.get("category"))
        amount = _to_float(row.get("co2_kg"))
        bucket[f"{category}_kg"] += amount
    return list(grouped.values())


def _fetch_daily_emissions_rows(cursor, user_id: int) -> list[dict[str, Any]]:
    cutoff_date = date.today() - timedelta(days=LOOKBACK_DAYS - 1)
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
    rows = list(cursor.fetchall() or [])
    return [
        {
            "date": _as_iso_date(row.get("date")),
            "transport_kg": _to_float(row.get("transport_kg")),
            "electricity_kg": _to_float(row.get("electricity_kg")),
            "food_kg": _to_float(row.get("food_kg")),
            "other_kg": _to_float(row.get("other_kg")),
        }
        for row in rows
    ]


def _dominant_category(row: dict[str, Any]) -> str:
    values = {
        "transport": _to_float(row.get("transport_kg")),
        "electricity": _to_float(row.get("electricity_kg")),
        "food": _to_float(row.get("food_kg")),
        "other": _to_float(row.get("other_kg")),
    }
    return max(values.items(), key=lambda item: item[1])[0]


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
    cursor.execute("SHOW TABLES LIKE 'user_activity'")
    has_user_activity = cursor.fetchone() is not None
    if has_user_activity:
        rows = _fetch_user_activity_rows(cursor, user_id)
        if rows:
            return rows, "user_activity"
    rows = _fetch_daily_emissions_rows(cursor, user_id)
    return rows, "daily_emissions"


def get_anomalies(user_id: int) -> dict[str, Any]:
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        _ensure_anomaly_table(cursor)

        rows, source_table = _fetch_recent_rows(cursor, user_id)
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
                "source_table": source_table,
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
                "source_table": source_table,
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
            "source_table": source_table,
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
    conn = None
    cursor = None
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        _ensure_anomaly_table(cursor)
        cursor.execute(
            """
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN severity = 'high' THEN 1 ELSE 0 END) AS high_count,
                SUM(CASE WHEN severity = 'medium' THEN 1 ELSE 0 END) AS medium_count,
                MAX(detected_at) AS last_detected
            FROM anomaly_logs
            WHERE user_id = %s
            """,
            (user_id,),
        )
        row = cursor.fetchone() or {}
        last_detected = row.get("last_detected")
        if isinstance(last_detected, datetime):
            last_detected_value = last_detected.isoformat(sep=" ", timespec="seconds")
        elif isinstance(last_detected, date):
            last_detected_value = last_detected.isoformat()
        else:
            last_detected_value = None
        return {
            "total": int(row.get("total") or 0),
            "high_count": int(row.get("high_count") or 0),
            "medium_count": int(row.get("medium_count") or 0),
            "last_detected": last_detected_value,
        }
    except MySQLError:
        return {
            "total": 0,
            "high_count": 0,
            "medium_count": 0,
            "last_detected": None,
        }
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


def build_anomaly_page_context(user_id: int) -> dict[str, Any]:
    result = get_anomalies(user_id)
    if result.get("status") == "insufficient_data":
        current_days = int(result.get("current_days") or 0)
        return {
            "today": date.today().isoformat(),
            "no_data": True,
            "days_needed": max(0, MIN_DAYS_REQUIRED - current_days),
            "anomaly_data": result,
            "anomaly_summary": get_anomaly_summary(user_id),
            "source_table": result.get("source_table", "user_activity"),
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
        "anomaly_summary": get_anomaly_summary(user_id),
        "source_table": result.get("source_table", "user_activity"),
    }
