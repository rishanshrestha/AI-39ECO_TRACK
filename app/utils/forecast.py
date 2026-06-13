from __future__ import annotations

import logging
import os
from datetime import date, datetime
from pathlib import Path
from typing import Any

import mysql.connector
from mysql.connector import Error as MySQLError
from dotenv import load_dotenv
import joblib
import numpy as np
import pandas as pd


GLOBAL_AVG_KG = 13.7
FORECAST_DAYS = 180
LOGGER = logging.getLogger(__name__)


def _project_root() -> Path:
    current = Path(__file__).resolve()
    for parent in current.parents:
        if (parent / ".env").exists():
            return parent
    return current.parents[2]


def _load_env() -> None:
    load_dotenv(_project_root() / ".env", override=False)


def _connect():
    _load_env()
    return mysql.connector.connect(
        host=os.environ.get("MYSQL_HOST", "localhost"),
        user=os.environ.get("MYSQL_USER", "root"),
        password=os.environ.get("MYSQL_PASSWORD", ""),
        database=os.environ.get("MYSQL_DB", "ecotrack_ai"),
        port=int(os.environ.get("MYSQL_PORT", "3306")),
    )


def _as_date(value: Any) -> date | None:
    if value is None:
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    try:
        return datetime.strptime(str(value), "%Y-%m-%d").date()
    except ValueError:
        return None


def _round_float(value: Any) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _safe_iso_date(value: Any) -> str | None:
    parsed = _as_date(value)
    return parsed.isoformat() if parsed else None


def _table_columns(cursor, table_name: str) -> set[str]:
    cursor.execute(f"SHOW COLUMNS FROM {table_name}")
    return {str(row.get("Field") or "").lower() for row in (cursor.fetchall() or [])}


def _pick_date_column(columns: set[str]) -> str | None:
    for candidate in ("date", "log_date", "created_at"):
        if candidate in columns:
            return candidate
    return None


def _forecast_model_path() -> Path:
    return _project_root() / "notebooks" / "forecast_model.pkl"


def _load_trained_forecast_model() -> tuple[Any | None, float]:
    path = _forecast_model_path()
    if not path.exists():
        LOGGER.warning("Forecast model artifact missing at %s", path)
        return None, 0.0
    try:
        payload = joblib.load(path)
    except Exception:
        LOGGER.exception("Failed to load forecast model artifact from %s", path)
        return None, 0.0

    if isinstance(payload, dict):
        model = payload.get("model")
        std = _round_float(payload.get("std"))
        return model, std
    return payload, 0.0


def _build_forecast_from_actuals(actuals: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not actuals:
        return []

    frame = pd.DataFrame(actuals).copy()
    if "date" not in frame.columns:
        return []

    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    frame = frame.dropna(subset=["date"]).sort_values("date").reset_index(drop=True)
    if frame.empty:
        return []

    for column in ("transport_kg", "electricity_kg", "food_kg", "other_kg"):
        if column not in frame.columns:
            frame[column] = 0.0

    frame["total_kg"] = (
        frame["transport_kg"].fillna(0)
        + frame["electricity_kg"].fillna(0)
        + frame["food_kg"].fillna(0)
        + frame["other_kg"].fillna(0)
    )
    frame["day_index"] = np.arange(len(frame))
    frame["day_of_week"] = frame["date"].dt.dayofweek
    frame["is_weekend"] = (frame["day_of_week"] >= 5).astype(int)
    frame["rolling_7day_avg"] = frame["total_kg"].rolling(7, min_periods=1).mean()
    frame["rolling_30day_avg"] = frame["total_kg"].rolling(30, min_periods=1).mean()

    model, std = _load_trained_forecast_model()
    feature_cols = ["day_index", "day_of_week", "is_weekend", "rolling_7day_avg", "rolling_30day_avg"]

    future_dates = pd.date_range(start=pd.Timestamp(date.today()), periods=FORECAST_DAYS, freq="D")
    future_df = pd.DataFrame({"date": future_dates})
    future_df["day_index"] = np.arange(len(frame), len(frame) + len(future_df))
    future_df["day_of_week"] = future_df["date"].dt.dayofweek
    future_df["is_weekend"] = (future_df["day_of_week"] >= 5).astype(int)

    last_row = frame.iloc[-1]
    last_7 = float(frame["total_kg"].tail(7).mean()) if not frame["total_kg"].tail(7).empty else float(last_row["total_kg"])
    last_30 = float(frame["total_kg"].tail(30).mean()) if not frame["total_kg"].tail(30).empty else float(last_row["total_kg"])
    future_df["rolling_7day_avg"] = float(last_row.get("rolling_7day_avg", last_7))
    future_df["rolling_30day_avg"] = float(last_row.get("rolling_30day_avg", last_30))

    if model is not None:
        try:
            future_df["predicted_kg"] = model.predict(future_df[feature_cols])
        except Exception:
            LOGGER.exception("Forecast model prediction failed; falling back to trend estimate")
            model = None

    if model is None:
        baseline = float(last_row.get("total_kg", 0))
        trend = baseline - last_7
        future_df["predicted_kg"] = np.maximum(0, baseline + (np.arange(len(future_df)) * trend * 0.1))
        std = std or max(0.5, float(frame["total_kg"].std(ddof=0) or 0) * 0.35)

    std = float(std or max(0.5, float(frame["total_kg"].std(ddof=0) or 0) * 0.35))
    future_df["lower_bound"] = np.maximum(0, future_df["predicted_kg"] - 1.28 * std)
    future_df["upper_bound"] = future_df["predicted_kg"] + 1.28 * std

    forecast_rows: list[dict[str, Any]] = []
    for row in future_df.itertuples(index=False):
        forecast_rows.append(
            {
                "target_date": pd.Timestamp(row.date).date().isoformat(),
                "predicted_kg": _round_float(row.predicted_kg),
                "lower_bound": _round_float(row.lower_bound),
                "upper_bound": _round_float(row.upper_bound),
            }
        )

    LOGGER.info(
        "Generated forecast rows: actuals=%s forecast=%s first=%s last=%s",
        len(frame),
        len(forecast_rows),
        forecast_rows[0]["target_date"] if forecast_rows else None,
        forecast_rows[-1]["target_date"] if forecast_rows else None,
    )
    return forecast_rows


def _fetch_actual_rows(user_id: int) -> list[dict[str, Any]]:
    conn = None
    cursor = None
    try:
        conn = _connect()
        cursor = conn.cursor(dictionary=True)
        columns = _table_columns(cursor, "daily_emissions")
        date_column = _pick_date_column(columns)
        if not date_column:
            return []
        cursor.execute(
            f"""
            SELECT `{date_column}` AS emission_date, transport_kg, electricity_kg, food_kg, other_kg
            FROM daily_emissions
            WHERE user_id = %s
            ORDER BY `{date_column}`
            """,
            (user_id,),
        )
        rows = cursor.fetchall() or []
        normalized: list[dict[str, Any]] = []
        for row in rows:
            row_date = _as_date(row.get("emission_date"))
            if not row_date:
                continue
            transport_kg = _round_float(row.get("transport_kg"))
            electricity_kg = _round_float(row.get("electricity_kg"))
            food_kg = _round_float(row.get("food_kg"))
            other_kg = _round_float(row.get("other_kg"))
            normalized.append(
                {
                    "date": row_date.isoformat(),
                    "transport_kg": transport_kg,
                    "electricity_kg": electricity_kg,
                    "food_kg": food_kg,
                    "other_kg": other_kg,
                    "total_kg": transport_kg + electricity_kg + food_kg + other_kg,
                }
            )
        normalized = normalized[-180:]
        LOGGER.info("Loaded %s actual forecast rows for user %s", len(normalized), user_id)
        return normalized
    except MySQLError:
        return []
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


def load_forecast(user_id: int) -> list[dict[str, Any]]:
    """Load actual emissions history for forecasting views."""
    return _fetch_actual_rows(user_id)


def get_forecast_cache(user_id: int) -> list[dict[str, Any]]:
    conn = None
    cursor = None
    try:
        conn = _connect()
        cursor = conn.cursor(dictionary=True)
        columns = _table_columns(cursor, "forecast_cache")
        required = {"target_date", "predicted_kg"}
        if not required.issubset(columns):
            return []
        cursor.execute(
            """
            SELECT target_date, predicted_kg, lower_bound, upper_bound
            FROM forecast_cache
            WHERE user_id = %s
            ORDER BY target_date
            """,
            (user_id,),
        )
        rows = cursor.fetchall() or []
        return [
            {
                "target_date": _safe_iso_date(row.get("target_date")),
                "predicted_kg": _round_float(row.get("predicted_kg")),
                "lower_bound": _round_float(row.get("lower_bound")),
                "upper_bound": _round_float(row.get("upper_bound")),
            }
            for row in rows
            if _as_date(row.get("target_date"))
        ]
    except MySQLError:
        return []
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


def get_forecast_summary(user_id: int, actuals: list[dict[str, Any]] | None = None, predictions: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    actuals = actuals if actuals is not None else _fetch_actual_rows(user_id)
    predictions = predictions if predictions is not None else get_forecast_cache(user_id)
    if not predictions and actuals:
        predictions = _build_forecast_from_actuals(actuals)

    predicted_values = [_round_float(row.get("predicted_kg")) for row in predictions]
    predicted_avg = sum(predicted_values) / len(predicted_values) if predicted_values else 0.0

    actual_values = [_round_float(row.get("total_kg")) for row in actuals[-30:]]
    actual_avg = sum(actual_values) / len(actual_values) if actual_values else 0.0

    trend_pct = ((predicted_avg - actual_avg) / actual_avg) * 100 if actual_avg > 0 else 0.0
    annual_projection = predicted_avg * 365
    vs_global_delta = predicted_avg - GLOBAL_AVG_KG

    return {
        "predicted_avg": round(predicted_avg, 2),
        "trend_pct": round(abs(trend_pct), 1),
        "trend_direction": "up" if trend_pct >= 0 else "down",
        "annual_projection": round(annual_projection, 1),
        "vs_global_avg_pct": round(abs((vs_global_delta / GLOBAL_AVG_KG) * 100) if GLOBAL_AVG_KG else 0.0, 1),
        "vs_global_direction": "above" if vs_global_delta >= 0 else "below",
        "vs_global_delta": round(vs_global_delta, 1),
        "actual_avg_30d": round(actual_avg, 2),
    }


def build_forecast_page_context(user_id: int) -> dict[str, Any]:
    actuals = load_forecast(user_id)
    predictions = get_forecast_cache(user_id)
    if not predictions and actuals:
        predictions = _build_forecast_from_actuals(actuals)
    summary = get_forecast_summary(user_id, actuals=actuals, predictions=predictions)
    return {
        "actuals": actuals,
        "predictions": predictions,
        "today": date.today().isoformat(),
        "no_data": not bool(actuals or predictions),
        **summary,
    }
