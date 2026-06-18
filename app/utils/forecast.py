from __future__ import annotations

import json
import logging
import math
from calendar import month_abbr, monthrange
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from mysql.connector import Error as MySQLError
import joblib
import numpy as np
import pandas as pd
from html import escape

from app.utils.extensions import get_db_connection


GLOBAL_AVG_KG = 13.7
FORECAST_DAYS = 180
HISTORY_WINDOW_DAYS = 45
LOGGER = logging.getLogger(__name__)


def _project_root() -> Path:
    current = Path(__file__).resolve()
    for parent in current.parents:
        if (parent / ".env").exists():
            return parent
    return current.parents[2]


def _connect():
    return get_db_connection()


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


def _svg_text(value: Any) -> str:
    return escape(str(value))


def _column_set(cursor, table_name: str) -> set[str]:
    cursor.execute(f"SHOW COLUMNS FROM `{table_name}`")
    columns = set()
    for row in cursor.fetchall() or []:
        if isinstance(row, dict):
            field = row.get("Field")
        elif isinstance(row, (tuple, list)) and row:
            field = row[0]
        else:
            field = None
        if field:
            columns.add(str(field).lower())
    return columns


def _pick_column_name(columns: set[str], candidates: tuple[str, ...]) -> str | None:
    for candidate in candidates:
        if candidate.lower() in columns:
            return candidate
    return None


def _rolling_display_values(values: list[float], window: int = 7) -> list[float]:
    if not values:
        return []
    series = pd.Series([_clamp_non_negative(value) for value in values], dtype="float64")
    smoothed = series.rolling(window=window, min_periods=1).mean().clip(lower=0)
    return [round(float(value), 3) for value in smoothed.tolist()]


def _chart_bounds(values: list[float]) -> tuple[float, float]:
    cleaned = [float(value) for value in values if value is not None]
    if not cleaned:
        return 0.0, 1.0

    min_value = min(cleaned)
    max_value = max(cleaned)
    y_min = min(0.0, float(np.floor(min_value)))
    # Keep a small buffer above the tallest data point so the line/band breathe
    # without letting the global benchmark dictate the chart height.
    y_max = float(np.ceil(max_value * 1.15))
    if y_max <= y_min:
        y_max = y_min + 1.0
    return y_min, y_max


def _build_chart_series(
    actuals: list[dict[str, Any]],
    predictions: list[dict[str, Any]],
    start_date: date | None = None,
    end_date: date | None = None,
    history_window_days: int = HISTORY_WINDOW_DAYS,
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
        end_date = end_date or max(actual_dates)
        history_floor = end_date - timedelta(days=max(1, history_window_days) - 1)
        # Show only the recent historical window so older values do not flatten
        # the left side of the chart with long placeholder runs.
        start_date = start_date or max(min(actual_dates), history_floor)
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
    actual_display = _rolling_display_values(actual_raw, window=window)
    forecast_display = _rolling_display_values(forecast_raw, window=window)

    forecast_spread_seed = max(
        float(pd.Series(actual_raw, dtype="float64").std(ddof=0) or 0) * 0.35,
        0.45,
    )
    forecast_widths = [
        forecast_spread_seed * float(np.sqrt(index + 1))
        for index in range(len(forecast_display))
    ]
    # The confidence band should expand gradually the farther we move from today.
    forecast_lower_display = [max(0.0, predicted - width) for predicted, width in zip(forecast_display, forecast_widths)]
    forecast_upper_display = [predicted + width for predicted, width in zip(forecast_display, forecast_widths)]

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
        "chart_min": start_date.isoformat() if start_date else date.today().isoformat(),
        "chart_max": forecast_dates[-1].isoformat() if forecast_dates else (end_date.isoformat() if end_date else date.today().isoformat()),
        "chart_y_min": _chart_bounds(actual_display + forecast_display + forecast_lower_display + forecast_upper_display)[0],
        "chart_y_max": _chart_bounds(actual_display + forecast_display + forecast_lower_display + forecast_upper_display)[1],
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


def _category_models_path() -> Path:
    return _project_root() / "notebooks" / "category_models.pkl"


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


def _load_category_prediction_std() -> float:
    path = _category_models_path()
    if not path.exists():
        return 0.0
    try:
        payload = joblib.load(path)
    except Exception:
        LOGGER.exception("Failed to load category prediction model artifact from %s", path)
        return 0.0
    if isinstance(payload, dict):
        return _round_float(payload.get("std"))
    return 0.0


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
    # Grow the uncertainty band smoothly so farther-out dates are always less
    # certain than near-term ones.
    band_seed = max(float(std or 0.0) * 0.35, 0.45)
    band_widths = band_seed * np.sqrt(np.arange(1, len(future_df) + 1, dtype=float))
    future_df["lower_bound"] = np.maximum(0, future_df["predicted_kg"] - band_widths)
    future_df["upper_bound"] = future_df["predicted_kg"] + band_widths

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


def _load_personal_footprint_actuals(
    cursor,
    user_id: int,
    window_start: date,
    window_end: date,
) -> tuple[list[dict[str, Any]], dict[str, Any]] | None:
    daily_totals: dict[date, dict[str, float]] = {}
    source_counts = 0

    def add_rows(table_name: str, date_candidates: tuple[str, ...], amount_expr: str, bucket: str, extra_where: str = "") -> None:
        nonlocal source_counts
        if not _has_table(cursor, table_name):
            return
        columns = _table_columns(cursor, table_name)
        date_column = _pick_date_column(columns)
        if not date_column:
            return
        if bucket == "other":
            where_clause = f"AND LOWER(category) NOT IN ('transport', 'electricity', 'food')" if extra_where == "" else f"AND ({extra_where})"
        else:
            where_clause = f"AND ({extra_where})" if extra_where else ""
        cursor.execute(
            f"""
            SELECT DATE(`{date_column}`) AS emission_date, COALESCE(SUM({amount_expr}), 0) AS total
            FROM `{table_name}`
            WHERE user_id = %s
              AND DATE(`{date_column}`) BETWEEN %s AND %s
              {where_clause}
            GROUP BY DATE(`{date_column}`)
            ORDER BY DATE(`{date_column}`)
            """,
            (user_id, window_start, window_end),
        )
        rows = cursor.fetchall() or []
        if not rows:
            return
        source_counts += len(rows)
        for row in rows:
            row_date = _as_date(row.get("emission_date"))
            if not row_date:
                continue
            if row_date not in daily_totals:
                daily_totals[row_date] = {key: 0.0 for key in ("transport", "electricity", "food", "other")}
            daily_totals[row_date][bucket] += _round_float(row.get("total"))

    add_rows("transport_logs", ("trip_date", "date", "logged_at", "created_at"), "co2_kg", "transport")
    add_rows("electricity_logs", ("logged_at", "created_at"), "co2_kg", "electricity")
    add_rows("meal_logs", ("log_date", "created_at"), "total_co2", "food")
    add_rows(
        "user_activity",
        ("activity_date", "created_at"),
        "co2_kg",
        "other",
        "LOWER(category) NOT IN ('transport', 'electricity', 'food')",
    )

    if not daily_totals:
        return None

    normalized: list[dict[str, Any]] = []
    for day in sorted(daily_totals):
        totals = daily_totals[day]
        total_kg = round(
            _round_float(totals.get("transport"))
            + _round_float(totals.get("electricity"))
            + _round_float(totals.get("food"))
            + _round_float(totals.get("other")),
            4,
        )
        normalized.append(
            {
                "date": day.isoformat(),
                "transport_kg": _round_float(totals.get("transport")),
                "electricity_kg": _round_float(totals.get("electricity")),
                "food_kg": _round_float(totals.get("food")),
                "other_kg": _round_float(totals.get("other")),
                "total_kg": total_kg,
            }
        )

    today = date.today()
    return normalized, {
        "today": today.isoformat(),
        "source_table": "personal_footprint_tables",
        "source_date_column": "mixed",
        "source_row_count": source_counts,
        "source_min_date": normalized[0]["date"] if normalized else None,
        "source_max_date": normalized[-1]["date"] if normalized else None,
        "query_anchor_date": normalized[-1]["date"] if normalized else today.isoformat(),
        "query_window_start": window_start.isoformat(),
        "query_window_end": window_end.isoformat(),
        "anchor_reason": "personal_footprint",
    }


def _load_actual_forecast_payload(user_id: int) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    conn = None
    cursor = None
    try:
        conn = _connect()
        cursor = conn.cursor(dictionary=True)
        today = date.today()
        window_start = today - timedelta(days=FORECAST_DAYS - 1)

        personal = _load_personal_footprint_actuals(cursor, user_id, window_start, today)
        if personal:
            normalized, meta = personal
            LOGGER.info("Loaded forecast actuals for user %s from personal footprint tables (%s rows)", user_id, len(normalized))
            return normalized, meta

        source = _resolve_emissions_source(cursor, user_id)
        if not source:
            LOGGER.info("No forecast source rows found for user %s", user_id)
            return [], {
                "today": today.isoformat(),
                "source_table": None,
                "source_date_column": None,
                "source_row_count": 0,
                "source_min_date": None,
                "source_max_date": None,
                "query_anchor_date": today.isoformat(),
                "query_window_start": window_start.isoformat(),
                "query_window_end": today.isoformat(),
                "anchor_reason": "none",
            }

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
    chart_series = _build_chart_series(
        actuals,
        predictions,
        start_date=query_start,
        end_date=query_end,
        history_window_days=HISTORY_WINDOW_DAYS,
        window=7,
    )
    summary = get_forecast_summary(user_id, actuals=actuals, predictions=predictions)
    anchor_date = _as_date(meta.get("query_anchor_date")) or date.today()
    y_min, y_max = _chart_bounds(
        [point["y"] for point in chart_series["actual_series"]]
        + [point["y"] for point in chart_series["forecast_series"]]
        + [point["y"] for point in chart_series["forecast_lower_series"]]
        + [point["y"] for point in chart_series["forecast_upper_series"]]
    )
    return {
        "actuals": actuals,
        "predictions": predictions,
        "chart_actuals": chart_series["actual_series"],
        "chart_predictions": chart_series["forecast_series"],
        "chart_prediction_upper": chart_series["forecast_upper_series"],
        "chart_prediction_lower": chart_series["forecast_lower_series"],
        "chart_y_min": y_min,
        "chart_y_max": y_max,
        "history_window_days": HISTORY_WINDOW_DAYS,
        "today": meta.get("today") or date.today().isoformat(),
        "chart_today": date.today().isoformat(),
        "chart_min": chart_series.get("chart_min") or (anchor_date - timedelta(days=HISTORY_WINDOW_DAYS)).isoformat(),
        "chart_max": chart_series.get("chart_max") or (anchor_date + timedelta(days=FORECAST_DAYS)).isoformat(),
        "forecast_meta": meta,
        "no_data": not bool(actuals or predictions),
        **summary,
    }


def _month_start(value: date) -> date:
    return value.replace(day=1)


def _add_months(value: date, months: int) -> date:
    month_index = value.year * 12 + (value.month - 1) + months
    year = month_index // 12
    month = month_index % 12 + 1
    return date(year, month, 1)


def _month_sequence(start_month: date, count: int) -> list[date]:
    return [_add_months(start_month, offset) for offset in range(count)]


def _forecast_period_months(period: str | None) -> int:
    normalized = (period or "6m").strip().lower()
    if normalized in {"3m", "3", "quarter", "q"}:
        return 3
    if normalized in {"1y", "12m", "year", "annual"}:
        return 12
    return 6


def _detect_monthly_source(cursor, user_id: int, start_month: date, end_month: date) -> dict[str, Any] | None:
    source_specs = (
        (
            "daily_emissions",
            """
            SELECT
                YEAR(`date`) AS year,
                MONTH(`date`) AS month,
                COALESCE(SUM(
                    COALESCE(transport_kg, 0)
                    + COALESCE(electricity_kg, 0)
                    + COALESCE(food_kg, 0)
                    + COALESCE(other_kg, 0)
                ), 0) AS total_kg
            FROM daily_emissions
            WHERE user_id = %s
              AND `date` BETWEEN %s AND %s
            GROUP BY YEAR(`date`), MONTH(`date`)
            ORDER BY year, month
            """,
            (user_id, start_month, end_month),
            "date",
        ),
        (
            "emission_logs",
            """
            SELECT YEAR(log_date) AS year, MONTH(log_date) AS month, COALESCE(SUM(total_kg), 0) AS total_kg
            FROM emission_logs
            WHERE user_id = %s
              AND log_date >= %s
              AND log_date <= %s
            GROUP BY YEAR(log_date), MONTH(log_date)
            ORDER BY year, month
            """,
            (user_id, start_month, end_month),
            "log_date",
        ),
        (
            "monthly_summaries",
            """
            SELECT year, month, COALESCE(total_kg, transport_kg + food_kg + electricity_kg) AS total_kg
            FROM monthly_summaries
            WHERE user_id = %s
              AND ((year > %s) OR (year = %s AND month >= %s))
              AND ((year < %s) OR (year = %s AND month <= %s))
            ORDER BY year, month
            """,
            (user_id, start_month.year, start_month.year, start_month.month, end_month.year, end_month.year, end_month.month),
            "month",
        ),
    )

    for table_name, query, params, date_field in source_specs:
        if not _has_table(cursor, table_name):
            continue
        try:
            cursor.execute(query, params)
            rows = cursor.fetchall() or []
        except Exception:
            LOGGER.exception("Monthly forecast source query failed for table %s", table_name)
            continue
        if rows:
            return {
                "table_name": table_name,
                "date_field": date_field,
                "rows": rows,
            }
    return None


def build_monthly_forecast_api_payload(user_id: int, period: str | None = None) -> dict[str, Any]:
    conn = None
    cursor = None
    try:
        conn = _connect()
        cursor = conn.cursor(dictionary=True)

        today = date.today()
        current_month = _month_start(today)
        history_months = _forecast_period_months(period)
        history_start = _add_months(current_month, -(history_months - 1))
        forecast_end = _add_months(current_month, 6)
        timeline = _month_sequence(history_start, history_months + 6)

        source = _detect_monthly_source(cursor, int(user_id), history_start, current_month)
        monthly_totals: dict[tuple[int, int], float] = {}
        if source:
            for row in source["rows"]:
                year = int(row.get("year") or 0)
                month = int(row.get("month") or 0)
                total_kg = _round_float(row.get("total_kg"))
                monthly_totals[(year, month)] = total_kg

        history_raw: list[float | None] = []
        for month_value in timeline[:history_months]:
            key = (month_value.year, month_value.month)
            total_kg = monthly_totals.get(key)
            if total_kg is None:
                history_raw.append(None)
                continue

            if month_value.year == today.year and month_value.month == today.month:
                divisor = max(1, today.day)
            else:
                divisor = monthrange(month_value.year, month_value.month)[1]
            history_raw.append(round(total_kg / divisor, 4))

        known_history = [value for value in history_raw if value is not None]
        if not known_history:
            global_pct = round(abs((-GLOBAL_AVG_KG / GLOBAL_AVG_KG) * 100), 1) if GLOBAL_AVG_KG else 0.0
            empty_length = len(timeline)
            return {
                "months": [month_abbr[month_value.month] for month_value in timeline],
                "history": [None] * empty_length,
                "forecast": [None] * empty_length,
                "upper_bound": [None] * empty_length,
                "lower_bound": [None] * empty_length,
                "global_avg": round(GLOBAL_AVG_KG, 1),
                "predicted_avg": 0.0,
                "trend_pct": 0.0,
                "trend_direction": "down",
                "annual_projection": 0.0,
                "vs_global_avg": round(-GLOBAL_AVG_KG, 1),
                "vs_global_avg_pct": global_pct,
                "updated_at": today.isoformat(),
                "no_data": True,
            }

        history_series = pd.Series([float(value) if value is not None else np.nan for value in history_raw], dtype="float64")
        history_series = history_series.ffill().bfill()
        smoothed_history = history_series.rolling(window=3, min_periods=1).mean().clip(lower=0).round(3).tolist()

        valid_points = [(idx, value) for idx, value in enumerate(smoothed_history) if value is not None and not pd.isna(value)]
        anchor_idx = history_months - 1
        anchor_value = float(smoothed_history[-1] or known_history[-1])
        recent_values = [float(value) for value in smoothed_history[-3:] if value is not None and not pd.isna(value)]
        recent_mean = float(np.mean(recent_values)) if recent_values else anchor_value

        if len(valid_points) >= 2:
            xs = np.array([idx for idx, _ in valid_points], dtype=float)
            ys = np.array([float(value) for _, value in valid_points], dtype=float)
            x_mean = float(xs.mean())
            y_mean = float(ys.mean())
            denom = float(np.sum((xs - x_mean) ** 2))
            slope = float(np.sum((xs - x_mean) * (ys - y_mean)) / denom) if denom else 0.0
            residuals = ys - (slope * (xs - x_mean) + y_mean)
            residual_std = float(np.std(residuals, ddof=0))
        else:
            slope = 0.0
            residual_std = 0.0

        base_denominator = max(abs(anchor_value), recent_mean, 0.1)
        monthly_rate = max(-0.3, min(0.3, slope / base_denominator))
        floor_value = max(0.1, recent_mean * 0.35)
        spread_seed = max(residual_std * 1.96, recent_mean * 0.12, 0.2)

        forecast_length = len(timeline)
        forecast_values: list[float | None] = [None] * forecast_length
        upper_bounds: list[float | None] = [None] * forecast_length
        lower_bounds: list[float | None] = [None] * forecast_length
        history_values = [round(float(value), 3) if value is not None and not pd.isna(value) else None for value in smoothed_history]
        history_values.extend([None] * 6)
        forecast_values[anchor_idx] = round(anchor_value, 3)

        previous_value = anchor_value
        for step in range(1, 7):
            damp = 0.9 ** (step - 1)
            projected = previous_value * (1 + monthly_rate * damp)
            projected = max(projected, floor_value)
            projected = round(projected, 3)
            target_index = anchor_idx + step
            if target_index < len(forecast_values):
                forecast_values[target_index] = projected
                spread = spread_seed * math.sqrt(step)
                if step > 0:
                    upper_bounds[target_index] = round(projected + spread, 3)
                    lower_bounds[target_index] = round(max(0.0, projected - spread), 3)
            previous_value = projected

        predicted_values = [value for value in forecast_values[anchor_idx:] if value is not None]
        predicted_avg = round(float(np.mean(predicted_values)) if predicted_values else anchor_value, 1)
        trend_delta = round(predicted_avg - anchor_value, 1)
        trend_pct = round((trend_delta / anchor_value) * 100, 1) if anchor_value else 0.0
        trend_direction = "down" if trend_delta <= 0 else "up"
        annual_projection = round(predicted_avg * 365, 1)
        vs_global_avg = round(predicted_avg - GLOBAL_AVG_KG, 1)
        vs_global_avg_pct = round(abs((vs_global_avg / GLOBAL_AVG_KG) * 100), 1) if GLOBAL_AVG_KG else 0.0

        return {
            "months": [month_abbr[month_value.month] for month_value in timeline],
            "history": history_values,
            "forecast": [round(value, 3) if value is not None else None for value in forecast_values],
            "upper_bound": upper_bounds,
            "lower_bound": lower_bounds,
            "global_avg": round(GLOBAL_AVG_KG, 1),
            "predicted_avg": round(predicted_avg, 3),
            "trend_pct": abs(trend_pct),
            "trend_direction": trend_direction,
            "annual_projection": round(annual_projection, 3),
            "vs_global_avg": round(vs_global_avg, 3),
            "vs_global_avg_pct": vs_global_avg_pct,
            "updated_at": today.isoformat(),
            "no_data": False,
        }
    except Exception:
        LOGGER.exception("Monthly forecast payload build failed for user %s", user_id)
        return {
            "months": [month_abbr[month_value.month] for month_value in _month_sequence(_month_start(date.today()), 12)],
            "history": [None] * 12,
            "forecast": [None] * 12,
            "upper_bound": [None] * 12,
            "lower_bound": [None] * 12,
            "global_avg": round(GLOBAL_AVG_KG, 1),
            "predicted_avg": 0.0,
            "trend_pct": 0.0,
            "trend_direction": "down",
            "annual_projection": 0.0,
            "vs_global_avg": round(-GLOBAL_AVG_KG, 1),
            "vs_global_avg_pct": 100.0,
            "updated_at": date.today().isoformat(),
            "no_data": True,
        }
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


def _load_prediction_actual_rows(user_id: int) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    conn = None
    cursor = None
    try:
        conn = _connect()
        cursor = conn.cursor(dictionary=True)
        def _load_table(table_name: str, date_candidates: tuple[str, ...], include_other: bool = True):
            if not _has_table(cursor, table_name):
                return [], None

            columns = _table_columns(cursor, table_name)
            date_column = _pick_column(columns, date_candidates)
            required = {"transport_kg", "electricity_kg", "food_kg"}
            if not date_column or not required.issubset(columns):
                return [], {
                    "source_table": table_name,
                    "source_date_column": date_column,
                    "source_row_count": 0,
                    "source_min_date": None,
                    "source_max_date": None,
                    "query_anchor_date": date.today().isoformat(),
                    "query_window_start": (date.today() - timedelta(days=FORECAST_DAYS - 1)).isoformat(),
                    "query_window_end": date.today().isoformat(),
                    "anchor_reason": "missing_columns",
                }

            cursor.execute(
                f"""
                SELECT COUNT(*) AS row_count, MIN(`{date_column}`) AS min_date, MAX(`{date_column}`) AS max_date
                FROM `{table_name}`
                WHERE user_id = %s
                """,
                (user_id,),
            )
            stats = cursor.fetchone() or {}
            row_count = int(stats.get("row_count") or 0)
            min_date = _as_date(stats.get("min_date"))
            max_date = _as_date(stats.get("max_date"))
            today = date.today()
            anchor_date = max_date or today
            window_start = anchor_date - timedelta(days=FORECAST_DAYS - 1)
            other_column = _pick_column(columns, ("other_kg", "other_co2", "co2_kg")) if include_other else None
            other_select = f"`{other_column}` AS `other_kg`" if other_column else "0 AS `other_kg`"
            cursor.execute(
                f"""
                SELECT `{date_column}` AS emission_date, transport_kg, electricity_kg, food_kg, {other_select}
                FROM `{table_name}`
                WHERE user_id = %s
                  AND `{date_column}` BETWEEN %s AND %s
                ORDER BY `{date_column}`
                """,
                (user_id, window_start, anchor_date),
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
            return normalized, {
                "today": today.isoformat(),
                "source_table": table_name,
                "source_date_column": date_column,
                "source_row_count": row_count,
                "source_min_date": min_date.isoformat() if min_date else None,
                "source_max_date": max_date.isoformat() if max_date else None,
                "query_anchor_date": anchor_date.isoformat(),
                "query_window_start": window_start.isoformat(),
                "query_window_end": anchor_date.isoformat(),
                "anchor_reason": "latest_available" if max_date and max_date < today else "today",
            }

        for table_name, candidates in (
            ("daily_emissions", ("log_date", "date", "created_at")),
            ("emission_logs", ("log_date", "date", "logged_at", "created_at")),
        ):
            normalized, meta = _load_table(table_name, candidates)
            if normalized:
                LOGGER.info("Loaded prediction actuals for user %s from %s (%s rows)", user_id, table_name, len(normalized))
                return normalized, meta

        # Monthly fallback: expand monthly totals into one pseudo-daily point per month-end.
        if _has_table(cursor, "monthly_summaries"):
            cursor.execute(
                """
                SELECT year, month, COALESCE(transport_kg, 0) AS transport_kg,
                       COALESCE(electricity_kg, 0) AS electricity_kg,
                       COALESCE(food_kg, 0) AS food_kg,
                       COALESCE(total_kg, 0) AS total_kg
                FROM monthly_summaries
                WHERE user_id = %s
                ORDER BY year, month
                """,
                (user_id,),
            )
            rows = cursor.fetchall() or []
            normalized = []
            for row in rows:
                try:
                    row_date = date(int(row.get("year")), int(row.get("month")), 1)
                except Exception:
                    continue
                transport_kg = _round_float(row.get("transport_kg"))
                electricity_kg = _round_float(row.get("electricity_kg"))
                food_kg = _round_float(row.get("food_kg"))
                total_kg = _round_float(row.get("total_kg")) or (transport_kg + electricity_kg + food_kg)
                normalized.append(
                    {
                        "date": row_date.isoformat(),
                        "transport_kg": transport_kg,
                        "electricity_kg": electricity_kg,
                        "food_kg": food_kg,
                        "other_kg": max(0.0, total_kg - transport_kg - electricity_kg - food_kg),
                        "total_kg": total_kg,
                    }
                )
            if normalized:
                today = date.today()
                return normalized, {
                    "today": today.isoformat(),
                    "source_table": "monthly_summaries",
                    "source_date_column": "year/month",
                    "source_row_count": len(normalized),
                    "source_min_date": normalized[0]["date"],
                    "source_max_date": normalized[-1]["date"],
                    "query_anchor_date": normalized[-1]["date"],
                    "query_window_start": normalized[0]["date"],
                    "query_window_end": normalized[-1]["date"],
                    "anchor_reason": "monthly_fallback",
                }

        today = date.today()
        return [], {
            "today": today.isoformat(),
            "source_table": None,
            "source_date_column": None,
            "source_row_count": 0,
            "source_min_date": None,
            "source_max_date": None,
            "query_anchor_date": today.isoformat(),
            "query_window_start": (today - timedelta(days=FORECAST_DAYS - 1)).isoformat(),
            "query_window_end": today.isoformat(),
            "anchor_reason": "none",
        }
    except MySQLError:
        LOGGER.exception("Failed to load prediction actual rows for user %s", user_id)
        today = date.today()
        return [], {
            "today": today.isoformat(),
            "source_table": "daily_emissions",
            "source_date_column": "date",
            "source_row_count": 0,
            "source_min_date": None,
            "source_max_date": None,
            "query_anchor_date": today.isoformat(),
            "query_window_start": (today - timedelta(days=FORECAST_DAYS - 1)).isoformat(),
            "query_window_end": today.isoformat(),
            "anchor_reason": "error",
        }
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()


def get_prediction_cache(user_id: int):
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            """
                SELECT target_date, predicted_total_kg,
                       predicted_transport_kg, predicted_electricity_kg,
                       predicted_food_kg, predicted_other_kg
                FROM prediction_cache
                WHERE user_id = %s
                ORDER BY target_date ASC
            """,
            (user_id,),
        )
        rows = cursor.fetchall()
        cursor.close()
        conn.close()
        return rows if rows else []
    except Exception as e:
        print(f"[ERROR] get_prediction_cache failed: {e}")
        return []


def _build_prediction_chart_series(
    actuals: list[dict[str, Any]],
    predictions: list[dict[str, Any]],
    band_std: float = 0.0,
    window: int = 7,
) -> dict[str, list[dict[str, Any]]]:
    actual_frame = pd.DataFrame(actuals or []).copy()
    if not actual_frame.empty and "date" in actual_frame.columns:
        actual_frame["date"] = pd.to_datetime(actual_frame["date"], errors="coerce")
        actual_frame = actual_frame.dropna(subset=["date"]).sort_values("date").reset_index(drop=True)
        if "total_kg" not in actual_frame.columns:
            actual_frame["total_kg"] = 0.0
        actual_frame["display_kg"] = _rolling_display_values(actual_frame["total_kg"].tolist(), window=window)
        actual_lookup = {pd.Timestamp(row.date).date(): _clamp_non_negative(row.display_kg) for row in actual_frame.itertuples(index=False)}
    else:
        actual_lookup = {}
        actual_frame = pd.DataFrame(columns=["date", "display_kg"])

    prediction_frame = pd.DataFrame(predictions or []).copy()
    if not prediction_frame.empty and "target_date" in prediction_frame.columns:
        prediction_frame["target_date"] = pd.to_datetime(prediction_frame["target_date"], errors="coerce")
        prediction_frame = prediction_frame.dropna(subset=["target_date"]).sort_values("target_date").reset_index(drop=True)
        if "predicted_total_kg" not in prediction_frame.columns:
            prediction_frame["predicted_total_kg"] = 0.0
        if "predicted_transport_kg" not in prediction_frame.columns:
            prediction_frame["predicted_transport_kg"] = 0.0
        if "predicted_electricity_kg" not in prediction_frame.columns:
            prediction_frame["predicted_electricity_kg"] = 0.0
        if "predicted_food_kg" not in prediction_frame.columns:
            prediction_frame["predicted_food_kg"] = 0.0
        if "predicted_other_kg" not in prediction_frame.columns:
            prediction_frame["predicted_other_kg"] = 0.0
    else:
        prediction_frame = pd.DataFrame(
            columns=[
                "target_date",
                "predicted_total_kg",
                "predicted_transport_kg",
                "predicted_electricity_kg",
                "predicted_food_kg",
                "predicted_other_kg",
            ]
        )

    if band_std <= 0:
        band_std = max(0.5, float(pd.Series(actual_frame.get("total_kg", pd.Series([], dtype="float64"))).std(ddof=0) or 0) * 0.35)

    lower_raw = [_clamp_non_negative(value - 1.28 * band_std) for value in prediction_frame["predicted_total_kg"].tolist()]
    upper_raw = [_clamp_non_negative(value + 1.28 * band_std) for value in prediction_frame["predicted_total_kg"].tolist()]

    if not actual_frame.empty:
        start_date = pd.Timestamp(actual_frame["date"].iloc[0]).date()
        end_date = pd.Timestamp(actual_frame["date"].iloc[-1]).date()
    elif not prediction_frame.empty:
        start_date = pd.Timestamp(prediction_frame["target_date"].iloc[0]).date()
        end_date = pd.Timestamp(prediction_frame["target_date"].iloc[-1]).date()
    else:
        today = date.today()
        start_date = end_date = today

    actual_calendar = list(pd.date_range(start=pd.Timestamp(start_date), end=pd.Timestamp(end_date), freq="D"))
    actual_series = actual_frame.set_index(actual_frame["date"].dt.date)["display_kg"].to_dict() if not actual_frame.empty else {}
    actual_chart = [
        {"x": day.date().isoformat(), "y": _clamp_non_negative(actual_series.get(day.date(), 0.0))}
        for day in actual_calendar
    ]

    combined_forecast_input = [actual_series.get(day.date(), 0.0) for day in actual_calendar] + [
        _clamp_non_negative(value) for value in prediction_frame["predicted_total_kg"].tolist()
    ]
    combined_forecast_display = _rolling_display_values(combined_forecast_input, window=window)
    forecast_display = combined_forecast_display[len(actual_calendar) :] if combined_forecast_display else []
    lower_display = _rolling_display_values([actual_series.get(day.date(), 0.0) for day in actual_calendar] + lower_raw, window=window)[len(actual_calendar) :]
    upper_display = _rolling_display_values([actual_series.get(day.date(), 0.0) for day in actual_calendar] + upper_raw, window=window)[len(actual_calendar) :]

    if len(forecast_display) < len(prediction_frame):
        forecast_display = _rolling_display_values(prediction_frame["predicted_total_kg"].tolist(), window=window)
    if len(lower_display) < len(prediction_frame):
        lower_display = lower_raw
    if len(upper_display) < len(prediction_frame):
        upper_display = upper_raw

    category_names = ("transport", "electricity", "food", "other")
    category_series: dict[str, list[dict[str, Any]]] = {name: [] for name in category_names}
    for key in category_names:
        raw_values = [_clamp_non_negative(value) for value in prediction_frame.get(f"predicted_{key}_kg", pd.Series([], dtype="float64")).tolist()]
        smoothed_values = _rolling_display_values(raw_values, window=window)
        category_series[key] = [
            {"x": pd.Timestamp(day).date().isoformat(), "y": _clamp_non_negative(value)}
            for day, value in zip(prediction_frame["target_date"].tolist(), smoothed_values)
        ]

    return {
        "actual_series": actual_chart,
        "forecast_series": [
            {"x": pd.Timestamp(row.target_date).date().isoformat(), "y": _clamp_non_negative(value)}
            for row, value in zip(prediction_frame.itertuples(index=False), forecast_display)
        ],
        "forecast_upper_series": [
            {"x": pd.Timestamp(row.target_date).date().isoformat(), "y": _clamp_non_negative(value)}
            for row, value in zip(prediction_frame.itertuples(index=False), upper_display)
        ],
        "forecast_lower_series": [
            {"x": pd.Timestamp(row.target_date).date().isoformat(), "y": _clamp_non_negative(value)}
            for row, value in zip(prediction_frame.itertuples(index=False), lower_display)
        ],
        "category_series": category_series,
    }


def _build_prediction_main_fallback_svg(actuals: list[dict[str, Any]], predictions: list[dict[str, Any]]) -> str:
    width = 1100
    height = 340
    left = 56
    right = 24
    top = 24
    bottom = 52
    plot_width = width - left - right
    plot_height = height - top - bottom

    combined: list[tuple[date, float, str]] = []
    for row in actuals or []:
        row_date = _as_date(row.get("date"))
        if row_date:
            combined.append((row_date, _clamp_non_negative(row.get("total_kg")), "actual"))
    for row in predictions or []:
        row_date = _as_date(row.get("target_date"))
        if row_date:
            combined.append((row_date, _clamp_non_negative(row.get("predicted_total_kg") or row.get("predicted_kg")), "pred"))

    combined.sort(key=lambda item: item[0])
    if not combined:
        today = date.today()
        combined = [(today, 0.0, "actual")]

    max_value = max([value for _, value, _ in combined] or [1.0] + [GLOBAL_AVG_KG])
    max_value = max(max_value, GLOBAL_AVG_KG, 1.0)
    scale = plot_height / (max_value * 1.18)

    def y(value: float) -> float:
        return top + plot_height - (float(value) * scale)

    def x(index: int) -> float:
        if len(combined) <= 1:
            return left + plot_width / 2
        return left + (plot_width * index / (len(combined) - 1))

    def build_path(kind: str) -> str:
        points = [
            f"{x(idx):.1f},{y(value):.1f}"
            for idx, (day, value, point_kind) in enumerate(combined)
            if point_kind == kind
        ]
        return "M " + " L ".join(points) if points else ""

    labels = []
    seen_months: set[tuple[int, int]] = set()
    for idx, (day, _, _) in enumerate(combined):
        marker = (day.year, day.month)
        if idx == 0 or marker not in seen_months or idx == len(combined) - 1:
            labels.append(f'<text x="{x(idx):.1f}" y="{height - 14}" text-anchor="middle">{_svg_text(day.strftime("%b"))}</text>')
            seen_months.add(marker)

    actual_path = build_path("actual")
    forecast_path = build_path("pred")
    actual_indexes = [idx for idx, (_, _, point_kind) in enumerate(combined) if point_kind == "actual"]
    area_path = ""
    if actual_path and actual_indexes:
        first_actual_x = x(actual_indexes[0])
        last_actual_x = x(actual_indexes[-1])
        area_path = f"{actual_path} L {last_actual_x:.1f},{height - bottom} L {first_actual_x:.1f},{height - bottom} Z"
    goal_y = y(GLOBAL_AVG_KG)

    return f"""
    <svg class="prediction-fallback-svg" viewBox="0 0 {width} {height}" role="img" aria-label="Prediction chart fallback" preserveAspectRatio="none">
      <rect x="0" y="0" width="{width}" height="{height}" rx="18" ry="18" />
      <g class="chart-grid">
        <line x1="{left}" y1="{top + plot_height:.1f}" x2="{width - right}" y2="{top + plot_height:.1f}" />
        <line x1="{left}" y1="{top + plot_height / 2:.1f}" x2="{width - right}" y2="{top + plot_height / 2:.1f}" />
        <line x1="{left}" y1="{goal_y:.1f}" x2="{width - right}" y2="{goal_y:.1f}" stroke-dasharray="8 6" />
      </g>
      <path class="chart-band" d="{area_path} L {x(0):.1f},{height - bottom} Z" />
      <path class="chart-line-actual" d="{actual_path}" />
      <path class="chart-line-forecast" d="{forecast_path}" />
      <g class="chart-center">
        <text x="{width - 150}" y="{goal_y - 6}" text-anchor="end">Global avg {GLOBAL_AVG_KG:.1f} kg</text>
      </g>
      <g class="chart-labels">{''.join(labels)}</g>
    </svg>
    """


def _build_prediction_category_fallback_svg(category_series: dict[str, list[dict[str, Any]]]) -> str:
    width = 1100
    height = 300
    colors = {
        "transport": "#2dd36f",
        "electricity": "#38bdf8",
        "food": "#f59e0b",
        "other": "#fb7185",
    }

    keys = ["transport", "electricity", "food", "other"]
    totals = {
        key: sum(_clamp_non_negative(item.get("y")) for item in category_series.get(key, []))
        for key in keys
    }
    total_sum = sum(totals.values())
    cx = width / 2 - 20
    cy = height / 2 - 8
    outer_r = 86
    inner_r = 54

    def polar(radius: float, angle_deg: float) -> tuple[float, float]:
        angle = math.radians(angle_deg - 90)
        return cx + radius * math.cos(angle), cy + radius * math.sin(angle)

    def slice_path(start_angle: float, end_angle: float) -> str:
        start_outer = polar(outer_r, start_angle)
        end_outer = polar(outer_r, end_angle)
        start_inner = polar(inner_r, start_angle)
        end_inner = polar(inner_r, end_angle)
        large_arc = 1 if (end_angle - start_angle) > 180 else 0
        return (
            f"M {start_outer[0]:.1f},{start_outer[1]:.1f} "
            f"A {outer_r},{outer_r} 0 {large_arc} 1 {end_outer[0]:.1f},{end_outer[1]:.1f} "
            f"L {end_inner[0]:.1f},{end_inner[1]:.1f} "
            f"A {inner_r},{inner_r} 0 {large_arc} 0 {start_inner[0]:.1f},{start_inner[1]:.1f} Z"
        )

    slices = []
    angle = 0.0
    for key in keys:
        value = totals[key]
        portion = (value / total_sum * 360.0) if total_sum > 0 else 0.0
        if portion <= 0:
            continue
        slices.append(f'<path d="{slice_path(angle, angle + portion)}" fill="{colors[key]}" />')
        angle += portion

    legend_x = width / 2 + 120
    legend_y = 78
    legend_items = []
    for index, key in enumerate(keys):
        value = totals[key]
        pct = (value / total_sum * 100.0) if total_sum > 0 else 0.0
        item_y = legend_y + index * 36
        legend_items.append(
            f'<rect x="{legend_x:.1f}" y="{item_y - 10:.1f}" width="12" height="12" rx="4" fill="{colors[key]}" />'
            f'<text x="{legend_x + 20:.1f}" y="{item_y:.1f}" text-anchor="start">{_svg_text(key.title())}: {value:.1f} kg ({pct:.1f}%)</text>'
        )

    return f"""
    <svg class="prediction-fallback-svg" viewBox="0 0 {width} {height}" role="img" aria-label="Category chart fallback" preserveAspectRatio="none">
      <rect x="0" y="0" width="{width}" height="{height}" rx="18" ry="18" />
      <g class="chart-center">
        <circle cx="{cx:.1f}" cy="{cy:.1f}" r="{outer_r}" fill="none" stroke="rgba(148, 163, 184, 0.16)" stroke-width="1.5" />
        {''.join(slices)}
        <circle cx="{cx:.1f}" cy="{cy:.1f}" r="{inner_r}" fill="rgba(18, 20, 42, 0.96)" />
        <text x="{cx:.1f}" y="{cy - 4:.1f}" text-anchor="middle">Category</text>
        <text x="{cx:.1f}" y="{cy + 16:.1f}" text-anchor="middle">share</text>
      </g>
      <g class="chart-legend">{''.join(legend_items)}</g>
    </svg>
    """


def get_prediction_summary(user_id, actuals=None, predictions=None):
    try:
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        from datetime import date, timedelta
        today = date.today()
        day_30 = today + timedelta(days=30)
        day_90 = today + timedelta(days=90)
        day_180 = today + timedelta(days=180)
        day_30_ago = today - timedelta(days=30)

        if predictions:
            future_rows = []
            for row in predictions:
                row_date = _as_date(row.get("target_date"))
                if not row_date:
                    continue
                future_rows.append(
                    {
                        "date": row_date,
                        "predicted_total_kg": _clamp_non_negative(row.get("predicted_total_kg") or row.get("predicted_kg")),
                        "predicted_transport_kg": _clamp_non_negative(row.get("predicted_transport_kg")),
                        "predicted_electricity_kg": _clamp_non_negative(row.get("predicted_electricity_kg")),
                        "predicted_food_kg": _clamp_non_negative(row.get("predicted_food_kg")),
                        "predicted_other_kg": _clamp_non_negative(row.get("predicted_other_kg")),
                    }
                )

            def _avg_in_window(end_date):
                values = [row["predicted_total_kg"] for row in future_rows if today <= row["date"] <= end_date]
                return float(np.mean(values)) if values else 0.0

            next_30_avg = _avg_in_window(day_30)
            next_90_avg = _avg_in_window(day_90)
            next_180_avg = _avg_in_window(day_180)
        else:
            cursor.execute(
                """
                  SELECT AVG(predicted_total_kg) as avg_kg
                  FROM prediction_cache
                  WHERE user_id = %s AND target_date BETWEEN %s AND %s
              """,
                (user_id, today, day_30),
            )
            next_30_avg = float((cursor.fetchone() or {}).get("avg_kg") or 0)

            cursor.execute(
                """
                  SELECT AVG(predicted_total_kg) as avg_kg
                  FROM prediction_cache
                  WHERE user_id = %s AND target_date BETWEEN %s AND %s
              """,
                (user_id, today, day_90),
            )
            next_90_avg = float((cursor.fetchone() or {}).get("avg_kg") or 0)

            cursor.execute(
                """
                  SELECT AVG(predicted_total_kg) as avg_kg
                  FROM prediction_cache
                  WHERE user_id = %s AND target_date BETWEEN %s AND %s
              """,
                (user_id, today, day_180),
            )
            next_180_avg = float((cursor.fetchone() or {}).get("avg_kg") or 0)

        if actuals is not None:
            last_30_totals: list[float] = []
            for row in actuals:
                row_date = _as_date(row.get("date"))
                if row_date and row_date >= day_30_ago:
                    last_30_totals.append(
                        _clamp_non_negative(row.get("total_kg"))
                        or (
                            _clamp_non_negative(row.get("transport_kg"))
                            + _clamp_non_negative(row.get("electricity_kg"))
                            + _clamp_non_negative(row.get("food_kg"))
                            + _clamp_non_negative(row.get("other_kg"))
                        )
                    )
            last_30_actual = float(np.mean(last_30_totals)) if last_30_totals else 0.0
        else:
            columns = _table_columns(cursor, "daily_emissions")
            date_column = _pick_date_column(columns)
            if date_column:
                total_expr = _source_total_sum_expression(columns)
                cursor.execute(
                    f"""
                      SELECT AVG({total_expr}) as avg_kg
                      FROM daily_emissions
                      WHERE user_id = %s AND DATE(`{date_column}`) >= %s
                  """,
                    (user_id, day_30_ago),
                )
                last_30_actual = float((cursor.fetchone() or {}).get("avg_kg") or 0)
            else:
                last_30_actual = 0.0

        trend_pct = ((next_30_avg - last_30_actual) / last_30_actual * 100) if last_30_actual else 0
        trend_direction = "up" if trend_pct > 0 else "down"
        annual_projection = round(next_180_avg * 365, 1)
        vs_global = round((next_30_avg / 13.7 - 1) * 100, 1) if next_30_avg else 0
        vs_global_direction = "above" if vs_global > 0 else "below"

        if predictions:
            rows = []
            for row in predictions:
                row_date = _as_date(row.get("target_date"))
                if not row_date:
                    continue
                rows.append(
                    {
                        "target_date": row_date,
                        "predicted_total_kg": _clamp_non_negative(row.get("predicted_total_kg") or row.get("predicted_kg")),
                        "predicted_transport_kg": _clamp_non_negative(row.get("predicted_transport_kg")),
                        "predicted_electricity_kg": _clamp_non_negative(row.get("predicted_electricity_kg")),
                        "predicted_food_kg": _clamp_non_negative(row.get("predicted_food_kg")),
                        "predicted_other_kg": _clamp_non_negative(row.get("predicted_other_kg")),
                    }
                )
            peak = max(rows, key=lambda row: row["predicted_total_kg"], default={})
            lowest = min(rows, key=lambda row: row["predicted_total_kg"], default={})
            days_above = sum(1 for row in rows if row["predicted_total_kg"] > 13.7)
            days_below = sum(1 for row in rows if row["predicted_total_kg"] <= 13.7)
            cats = {
                "transport": float(np.mean([row["predicted_transport_kg"] for row in rows])) if rows else 0.0,
                "electricity": float(np.mean([row["predicted_electricity_kg"] for row in rows])) if rows else 0.0,
                "food": float(np.mean([row["predicted_food_kg"] for row in rows])) if rows else 0.0,
                "other": float(np.mean([row["predicted_other_kg"] for row in rows])) if rows else 0.0,
            }
        else:
            cursor.execute(
                """
                  SELECT target_date, predicted_total_kg
                  FROM prediction_cache WHERE user_id = %s
                  ORDER BY predicted_total_kg DESC LIMIT 1
              """,
                (user_id,),
            )
            peak = cursor.fetchone() or {}

            cursor.execute(
                """
                  SELECT target_date, predicted_total_kg
                  FROM prediction_cache WHERE user_id = %s
                  ORDER BY predicted_total_kg ASC LIMIT 1
              """,
                (user_id,),
            )
            lowest = cursor.fetchone() or {}

            cursor.execute(
                """
                  SELECT COUNT(*) as cnt FROM prediction_cache
                  WHERE user_id = %s AND predicted_total_kg > 13.7
              """,
                (user_id,),
            )
            days_above = int((cursor.fetchone() or {}).get("cnt") or 0)

            cursor.execute(
                """
                  SELECT COUNT(*) as cnt FROM prediction_cache
                  WHERE user_id = %s AND predicted_total_kg <= 13.7
              """,
                (user_id,),
            )
            days_below = int((cursor.fetchone() or {}).get("cnt") or 0)

            cursor.execute(
                """
                  SELECT AVG(predicted_transport_kg) as transport,
                         AVG(predicted_electricity_kg) as electricity,
                         AVG(predicted_food_kg) as food,
                         AVG(predicted_other_kg) as other
                  FROM prediction_cache WHERE user_id = %s
              """,
                (user_id,),
            )
            cats = cursor.fetchone() or {}

        cursor.close()
        conn.close()

        return {
            "next_30_avg": round(float(next_30_avg), 2),
            "next_90_avg": round(float(next_90_avg), 2),
            "next_180_avg": round(float(next_180_avg), 2),
            "trend_pct": round(float(trend_pct), 1),
            "trend_direction": trend_direction,
            "annual_projection": annual_projection,
            "vs_global_avg_pct": vs_global,
            "vs_global_direction": vs_global_direction,
            "peak_day": str(peak.get("target_date", "")),
            "peak_kg": round(float(peak.get("predicted_total_kg", 0) or 0), 2),
            "lowest_day": str(lowest.get("target_date", "")),
            "lowest_kg": round(float(lowest.get("predicted_total_kg", 0) or 0), 2),
            "days_above_global": days_above,
            "days_below_global": days_below,
            "category_breakdown": {
                "transport": round(float(cats.get("transport") or 0), 2),
                "electricity": round(float(cats.get("electricity") or 0), 2),
                "food": round(float(cats.get("food") or 0), 2),
                "other": round(float(cats.get("other") or 0), 2),
            },
        }
    except Exception as e:
        print(f"[ERROR] get_prediction_summary failed: {e}")
        return {}


def build_prediction_page_context(user_id: int) -> dict[str, Any]:
    actuals, meta = _load_prediction_actual_rows(user_id)
    predictions = get_prediction_cache(user_id)
    band_std = _load_category_prediction_std()
    if not predictions and actuals:
        raw_predictions = _build_forecast_from_actuals(actuals)
        total_actual = sum(_clamp_non_negative(row.get("total_kg")) for row in actuals) or 0.0
        transport_actual = sum(_clamp_non_negative(row.get("transport_kg")) for row in actuals)
        electricity_actual = sum(_clamp_non_negative(row.get("electricity_kg")) for row in actuals)
        food_actual = sum(_clamp_non_negative(row.get("food_kg")) for row in actuals)
        other_actual = sum(_clamp_non_negative(row.get("other_kg")) for row in actuals)
        if total_actual > 0:
            shares = {
                "transport": transport_actual / total_actual,
                "electricity": electricity_actual / total_actual,
                "food": food_actual / total_actual,
                "other": other_actual / total_actual,
            }
        else:
            shares = {"transport": 0.35, "electricity": 0.25, "food": 0.30, "other": 0.10}
        predictions = []
        for row in raw_predictions:
            total_value = _clamp_non_negative(row.get("predicted_kg"))
            predictions.append(
                {
                    "target_date": row.get("target_date"),
                    "predicted_total_kg": total_value,
                    "predicted_kg": total_value,
                    "predicted_transport_kg": round(total_value * shares["transport"], 2),
                    "predicted_electricity_kg": round(total_value * shares["electricity"], 2),
                    "predicted_food_kg": round(total_value * shares["food"], 2),
                    "predicted_other_kg": round(total_value * shares["other"], 2),
                }
            )
    chart_series = _build_prediction_chart_series(actuals, predictions, band_std=band_std, window=7)
    summary = get_prediction_summary(user_id, actuals=actuals, predictions=predictions)
    anchor_date = _as_date(meta.get("query_anchor_date")) or date.today()
    no_data = not bool(actuals or predictions)
    return {
        "actuals": actuals,
        "predictions": predictions,
        "actuals_json": json.dumps(actuals, default=str),
        "predictions_json": json.dumps(predictions, default=str),
        "chart_actuals": chart_series["actual_series"],
        "chart_predictions": chart_series["forecast_series"],
        "chart_prediction_upper": chart_series["forecast_upper_series"],
        "chart_prediction_lower": chart_series["forecast_lower_series"],
        "category_chart": chart_series["category_series"],
        "chart_fallback_main": _build_prediction_main_fallback_svg(actuals, predictions),
        "chart_fallback_category": _build_prediction_category_fallback_svg(chart_series["category_series"]),
        "category_band_std": band_std,
        "today": date.today().isoformat(),
        "chart_today": date.today().isoformat(),
        "chart_min": chart_series["actual_series"][0]["x"] if chart_series["actual_series"] else anchor_date.isoformat(),
        "chart_max": chart_series["forecast_series"][-1]["x"] if chart_series["forecast_series"] else anchor_date.isoformat(),
        "forecast_meta": meta,
        "no_data": no_data,
        "no_data_message": "Run the forecast notebook first or wait for the scheduler to generate predictions" if no_data else "",
        **summary,
    }
