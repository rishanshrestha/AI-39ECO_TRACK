from __future__ import annotations

import logging
import os
from datetime import date, datetime, timedelta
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


def _clamp_non_negative(value: Any) -> float:
    return max(0.0, _round_float(value))


def _rolling_display_values(values: list[float], window: int = 7) -> list[float]:
    if not values:
        return []
    series = pd.Series([_clamp_non_negative(value) for value in values], dtype="float64")
    smoothed = series.rolling(window=window, min_periods=1).mean().clip(lower=0)
    return [round(float(value), 3) for value in smoothed.tolist()]


def _build_chart_series(
    actuals: list[dict[str, Any]],
    predictions: list[dict[str, Any]],
    start_date: date | None = None,
    end_date: date | None = None,
    window: int = 7,
) -> dict[str, list[dict[str, Any]]]:
    actual_lookup: dict[date, float] = {}
    actual_dates: list[date] = []
    for row in actuals or []:
        row_date = _as_date(row.get("date"))
        if not row_date:
            continue
        actual_lookup[row_date] = _clamp_non_negative(row.get("total_kg"))
        actual_dates.append(row_date)

    prediction_rows: list[dict[str, Any]] = []
    for row in predictions or []:
        row_date = _as_date(row.get("target_date"))
        if not row_date:
            continue
        prediction_rows.append(
            {
                "date": row_date,
                "predicted_kg": _clamp_non_negative(row.get("predicted_kg")),
                "lower_bound": _clamp_non_negative(row.get("lower_bound")),
                "upper_bound": _clamp_non_negative(row.get("upper_bound")),
            }
        )
    prediction_rows.sort(key=lambda item: item["date"])

    if actual_dates:
        start_date = start_date or min(actual_dates)
        end_date = end_date or max(actual_dates)
    elif prediction_rows:
        start_date = start_date or prediction_rows[0]["date"]
        end_date = end_date or prediction_rows[-1]["date"]
    else:
        today = date.today()
        start_date = start_date or today
        end_date = end_date or today

    actual_calendar = list(pd.date_range(start=pd.Timestamp(start_date), end=pd.Timestamp(end_date), freq="D"))
    actual_raw = [actual_lookup.get(day.date(), 0.0) for day in actual_calendar]

    forecast_dates = [row["date"] for row in prediction_rows]
    forecast_raw = [row["predicted_kg"] for row in prediction_rows]
    lower_raw = [row["lower_bound"] for row in prediction_rows]
    upper_raw = [row["upper_bound"] for row in prediction_rows]

    combined_pred_display = _rolling_display_values(actual_raw + forecast_raw, window=window)
    combined_lower_display = _rolling_display_values(actual_raw + lower_raw, window=window)
    combined_upper_display = _rolling_display_values(actual_raw + upper_raw, window=window)

    actual_display = combined_pred_display[: len(actual_calendar)] if combined_pred_display else _rolling_display_values(actual_raw, window=window)
    forecast_display = combined_pred_display[len(actual_calendar):] if combined_pred_display else _rolling_display_values(forecast_raw, window=window)
    lower_display = combined_lower_display[len(actual_calendar):] if combined_lower_display else _rolling_display_values(lower_raw, window=window)
    upper_display = combined_upper_display[len(actual_calendar):] if combined_upper_display else _rolling_display_values(upper_raw, window=window)

    forecast_lower_display = [min(lower, predicted) for lower, predicted in zip(lower_display, forecast_display)]
    forecast_upper_display = [max(upper, predicted) for upper, predicted in zip(upper_display, forecast_display)]

    return {
        "actual_series": [
            {"x": day.date().isoformat(), "y": _clamp_non_negative(value)}
            for day, value in zip(actual_calendar, actual_display)
        ],
        "forecast_series": [
            {"x": day.isoformat(), "y": _clamp_non_negative(value)}
            for day, value in zip(forecast_dates, forecast_display)
        ],
        "forecast_upper_series": [
            {"x": day.isoformat(), "y": _clamp_non_negative(value)}
            for day, value in zip(forecast_dates, forecast_upper_display)
        ],
        "forecast_lower_series": [
            {"x": day.isoformat(), "y": _clamp_non_negative(value)}
            for day, value in zip(forecast_dates, forecast_lower_display)
        ],
    }


def _has_table(cursor, table_name: str) -> bool:
    cursor.execute("SHOW TABLES LIKE %s", (table_name,))
    return cursor.fetchone() is not None


def _table_columns(cursor, table_name: str) -> dict[str, str]:
    cursor.execute(f"SHOW COLUMNS FROM `{table_name}`")
    return {
        str(row.get("Field") or "").lower(): str(row.get("Field") or "")
        for row in (cursor.fetchall() or [])
        if row.get("Field")
    }


def _pick_column(columns: dict[str, str], candidates: tuple[str, ...]) -> str | None:
    for candidate in candidates:
        actual = columns.get(candidate.lower())
        if actual:
            return actual
    return None


def _pick_date_column(columns: dict[str, str]) -> str | None:
    return _pick_column(columns, ("log_date", "date", "created_at", "logged_at"))


def _source_total_sum_expression(columns: dict[str, str]) -> str:
    total_column = _pick_column(columns, ("total_kg", "total_co2"))
    if total_column:
        return f"COALESCE(`{total_column}`, 0)"

    component_groups = (
        ("transport_kg", "transport_co2"),
        ("electricity_kg", "electricity_co2"),
        ("food_kg", "food_co2"),
        ("other_kg", "other_co2", "co2_kg"),
    )
    parts: list[str] = []
    for group in component_groups:
        column = _pick_column(columns, group)
        if column:
            parts.append(f"COALESCE(`{column}`, 0)")
    return " + ".join(parts) if parts else "0"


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

    future_start = frame["date"].iloc[-1].normalize() + pd.Timedelta(days=1)
    future_dates = pd.date_range(start=future_start, periods=FORECAST_DAYS, freq="D")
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
            future_df["predicted_kg"] = pd.to_numeric(future_df["predicted_kg"], errors="coerce").fillna(0).clip(lower=0)
            LOGGER.info("Forecast model prediction completed successfully for %s rows", len(future_df))
        except Exception:
            LOGGER.exception("Forecast model prediction failed; falling back to trend estimate")
            model = None

    if model is None:
        baseline = float(last_row.get("total_kg", 0))
        trend = baseline - last_7
        future_df["predicted_kg"] = np.maximum(0, baseline + (np.arange(len(future_df)) * trend * 0.1))
        std = std or max(0.5, float(frame["total_kg"].std(ddof=0) or 0) * 0.35)

    std = float(std or max(0.5, float(frame["total_kg"].std(ddof=0) or 0) * 0.35))
    future_df["predicted_kg"] = pd.to_numeric(future_df["predicted_kg"], errors="coerce").fillna(0).clip(lower=0)
    future_df["lower_bound"] = np.maximum(0, future_df["predicted_kg"] - 1.28 * std)
    future_df["upper_bound"] = np.maximum(future_df["lower_bound"], future_df["predicted_kg"] + 1.28 * std)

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


def _resolve_emissions_source(cursor, user_id: int) -> dict[str, Any] | None:
    candidates: list[dict[str, Any]] = []
    for table_name in ("daily_emissions", "emission_logs"):
        if not _has_table(cursor, table_name):
            continue
        columns = _table_columns(cursor, table_name)
        date_column = _pick_date_column(columns)
        if not date_column:
            continue
        total_sum_expression = _source_total_sum_expression(columns)
        cursor.execute(
            f"""
            SELECT
                COUNT(*) AS row_count,
                MIN(DATE(`{date_column}`)) AS min_date,
                MAX(DATE(`{date_column}`)) AS max_date,
                COALESCE(SUM({total_sum_expression}), 0) AS total_sum
            FROM `{table_name}`
            WHERE user_id = %s
            """,
            (user_id,),
        )
        stats = cursor.fetchone() or {}
        row_count = int(stats.get("row_count") or 0)
        min_date = _as_date(stats.get("min_date"))
        max_date = _as_date(stats.get("max_date"))
        total_sum = _round_float(stats.get("total_sum"))
        candidates.append(
            {
                "table_name": table_name,
                "columns": columns,
                "date_column": date_column,
                "row_count": row_count,
                "min_date": min_date,
                "max_date": max_date,
                "total_sum": total_sum,
            }
        )

    candidates = [candidate for candidate in candidates if candidate["row_count"] > 0]
    if not candidates:
        return None
    return max(
        candidates,
        key=lambda candidate: (
            candidate["total_sum"],
            candidate["row_count"],
            candidate["max_date"] or date.min,
            1 if candidate["table_name"] == "daily_emissions" else 0,
        ),
    )


def _load_actual_forecast_payload(user_id: int) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    conn = None
    cursor = None
    try:
        conn = _connect()
        cursor = conn.cursor(dictionary=True)
        source = _resolve_emissions_source(cursor, user_id)
        if not source:
            LOGGER.info("No forecast source rows found for user %s", user_id)
            return [], {
                "today": date.today().isoformat(),
                "source_table": None,
                "source_date_column": None,
                "source_row_count": 0,
                "source_min_date": None,
                "source_max_date": None,
                "query_anchor_date": date.today().isoformat(),
                "query_window_start": (date.today() - timedelta(days=FORECAST_DAYS)).isoformat(),
                "query_window_end": date.today().isoformat(),
                "anchor_reason": "none",
            }

        today = date.today()
        source_latest = source["max_date"] or today
        if source_latest and (today - source_latest) <= timedelta(days=30):
            query_anchor_date = today
            anchor_reason = "today"
        else:
            query_anchor_date = source_latest
            anchor_reason = "latest_available"

        query_window_start = query_anchor_date - timedelta(days=FORECAST_DAYS)
        query_window_end = query_anchor_date

        select_bits = [f"DATE(`{source['date_column']}`) AS emission_date"]
        component_aliases = {
            "transport_kg": ("transport_kg", "transport_co2"),
            "electricity_kg": ("electricity_kg", "electricity_co2"),
            "food_kg": ("food_kg", "food_co2", "total_co2"),
            "other_kg": ("other_kg", "other_co2", "co2_kg"),
            "total_kg": ("total_kg", "total_co2"),
        }
        for alias, candidates in component_aliases.items():
            actual = _pick_column(source["columns"], candidates)
            if actual:
                select_bits.append(f"`{actual}` AS `{alias}`")

        cursor.execute(
            f"""
            SELECT {", ".join(select_bits)}
            FROM `{source["table_name"]}`
            WHERE user_id = %s
              AND DATE(`{source["date_column"]}`) BETWEEN %s AND %s
            ORDER BY DATE(`{source["date_column"]}`)
            """,
            (user_id, query_window_start, query_window_end),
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
            explicit_total = _round_float(row.get("total_kg"))
            total_kg = explicit_total if explicit_total else (transport_kg + electricity_kg + food_kg + other_kg)
            normalized.append(
                {
                    "date": row_date.isoformat(),
                    "transport_kg": transport_kg,
                    "electricity_kg": electricity_kg,
                    "food_kg": food_kg,
                    "other_kg": other_kg,
                    "total_kg": total_kg,
                }
            )

        LOGGER.info(
            "Loaded forecast actuals for user %s from %s (%s rows in table, %s rows in window %s..%s, table range %s..%s, anchor=%s via %s)",
            user_id,
            source["table_name"],
            source["row_count"],
            len(normalized),
            query_window_start.isoformat(),
            query_window_end.isoformat(),
            source["min_date"].isoformat() if source["min_date"] else None,
            source["max_date"].isoformat() if source["max_date"] else None,
            query_anchor_date.isoformat(),
            anchor_reason,
        )
        return normalized, {
            "today": today.isoformat(),
            "source_table": source["table_name"],
            "source_date_column": source["date_column"],
            "source_row_count": source["row_count"],
            "source_min_date": source["min_date"].isoformat() if source["min_date"] else None,
            "source_max_date": source["max_date"].isoformat() if source["max_date"] else None,
            "query_anchor_date": query_anchor_date.isoformat(),
            "query_window_start": query_window_start.isoformat(),
            "query_window_end": query_window_end.isoformat(),
            "anchor_reason": anchor_reason,
        }
    except MySQLError:
        LOGGER.exception("Failed to load forecast actual rows for user %s", user_id)
        today = date.today()
        return [], {
            "today": today.isoformat(),
            "source_table": None,
            "source_date_column": None,
            "source_row_count": 0,
            "source_min_date": None,
            "source_max_date": None,
            "query_anchor_date": today.isoformat(),
            "query_window_start": (today - timedelta(days=FORECAST_DAYS)).isoformat(),
            "query_window_end": today.isoformat(),
            "anchor_reason": "error",
        }
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


def load_forecast(user_id: int) -> list[dict[str, Any]]:
    """Load actual emissions history for forecasting views."""
    rows, _meta = _load_actual_forecast_payload(user_id)
    return rows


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
    if actuals is None:
        actuals, _meta = _load_actual_forecast_payload(user_id)
    if predictions is None:
        predictions = _build_forecast_from_actuals(actuals) if actuals else get_forecast_cache(user_id)
    elif not predictions and actuals:
        predictions = _build_forecast_from_actuals(actuals)
    if not predictions:
        predictions = get_forecast_cache(user_id)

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
    actuals, meta = _load_actual_forecast_payload(user_id)
    predictions = _build_forecast_from_actuals(actuals) if actuals else []
    if not predictions:
        predictions = get_forecast_cache(user_id)
    query_start = _as_date(meta.get("query_window_start"))
    query_end = _as_date(meta.get("query_window_end"))
    chart_series = _build_chart_series(actuals, predictions, start_date=query_start, end_date=query_end, window=7)
    summary = get_forecast_summary(user_id, actuals=actuals, predictions=predictions)
    anchor_date = _as_date(meta.get("query_anchor_date")) or date.today()
    return {
        "actuals": actuals,
        "predictions": predictions,
        "chart_actuals": chart_series["actual_series"],
        "chart_predictions": chart_series["forecast_series"],
        "chart_prediction_upper": chart_series["forecast_upper_series"],
        "chart_prediction_lower": chart_series["forecast_lower_series"],
        "today": meta.get("today") or date.today().isoformat(),
        "chart_today": date.today().isoformat(),
        "chart_min": (anchor_date - timedelta(days=FORECAST_DAYS)).isoformat(),
        "chart_max": (anchor_date + timedelta(days=FORECAST_DAYS)).isoformat(),
        "forecast_meta": meta,
        "no_data": not bool(actuals or predictions),
        **summary,
    }
