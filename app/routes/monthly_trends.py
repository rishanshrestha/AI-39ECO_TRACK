from __future__ import annotations

import json
from calendar import month_abbr
from datetime import date, datetime
from statistics import fmean
from typing import Any

from dateutil.relativedelta import relativedelta
from flask import Blueprint, jsonify, render_template, request
from flask_login import current_user, login_required

from app.extensions import csrf, mysql
from app.models.monthly_trends import get_monthly_summaries, refresh_monthly_summary, _raw_month_totals

monthly_trends_bp = Blueprint("monthly_trends", __name__)

PERIOD_MONTHS = {
    "3m": 3,
    "6m": 6,
    "1y": 12,
}


def _table_exists(cursor, table_name: str) -> bool:
    cursor.execute("SHOW TABLES LIKE %s", (table_name,))
    return cursor.fetchone() is not None


def _table_columns(cursor, table_name: str) -> set[str]:
    cursor.execute(f"SHOW COLUMNS FROM {table_name}")
    return {str(row["Field"]).lower() for row in (cursor.fetchall() or [])}


def _to_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value if value is not None else default)
    except (TypeError, ValueError):
        return float(default)


def _month_key(month_value: date) -> str:
    return month_value.strftime("%Y-%m")


def _short_month(month_value: date) -> str:
    return month_abbr[month_value.month]


def _month_label(month_value: date) -> str:
    return month_value.strftime("%b %Y")


def _normalize_period(period: str | None) -> str:
    key = str(period or "6m").strip().lower()
    return key if key in PERIOD_MONTHS else "6m"


def _goal_kg(cursor, user_id: int) -> float:
    if _table_exists(cursor, "user_goals"):
        columns = _table_columns(cursor, "user_goals")
        if "monthly_goal_kg" in columns:
            cursor.execute(
                "SELECT COALESCE(monthly_goal_kg, 270) AS goal_kg FROM user_goals WHERE user_id = %s LIMIT 1",
                (user_id,),
            )
            row = cursor.fetchone() or {}
            return _to_float(row.get("goal_kg"), 270.0)
        if "goal_kg" in columns:
            cursor.execute(
                "SELECT COALESCE(goal_kg, 270) AS goal_kg FROM user_goals WHERE user_id = %s LIMIT 1",
                (user_id,),
            )
            row = cursor.fetchone() or {}
            return _to_float(row.get("goal_kg"), 270.0)

    if _table_exists(cursor, "users"):
        columns = _table_columns(cursor, "users")
        if "monthly_goal_kg" in columns:
            cursor.execute(
                "SELECT COALESCE(monthly_goal_kg, 270) AS goal_kg FROM users WHERE id = %s LIMIT 1",
                (user_id,),
            )
            row = cursor.fetchone() or {}
            return _to_float(row.get("goal_kg"), 270.0)
        if "goal_kg" in columns:
            cursor.execute(
                "SELECT COALESCE(goal_kg, 270) AS goal_kg FROM users WHERE id = %s LIMIT 1",
                (user_id,),
            )
            row = cursor.fetchone() or {}
            return _to_float(row.get("goal_kg"), 270.0)

    return 270.0


def _build_monthly_trends_payload(user_id: int, period: str | None = "6m") -> dict[str, Any]:
    period_key = _normalize_period(period)
    month_count = PERIOD_MONTHS[period_key]
    end_month = date.today().replace(day=1)
    start_month = end_month - relativedelta(months=month_count - 1)

    cursor = mysql.connection.cursor()
    try:
        goal_kg = _goal_kg(cursor, user_id)

        monthly_rows: list[dict[str, Any]] = []
        monthly_totals: list[dict[str, Any]] = []
        monthly_by_cat: list[dict[str, Any]] = []
        mom_deltas: list[dict[str, Any]] = []
        zero_months = 0

        previous_total: float | None = None
        for index in range(month_count):
            month_value = start_month + relativedelta(months=index)
            key = _month_key(month_value)
            source_totals = _raw_month_totals(cursor, user_id, month_value)

            transport_kg = round(_to_float(source_totals.get("transport")), 2)
            electricity_kg = round(_to_float(source_totals.get("electricity")), 2)
            food_kg = round(_to_float(source_totals.get("food")), 2)
            other_kg = round(_to_float(source_totals.get("other")), 2)
            total_kg = round(transport_kg + electricity_kg + food_kg + other_kg, 2)

            zero_months += 1 if total_kg == 0 else 0

            row = {
                "year": month_value.year,
                "month": month_value.month,
                "month_key": key,
                "month_label": _month_label(month_value),
                "short_label": _short_month(month_value),
                "transport_kg": transport_kg,
                "electricity_kg": electricity_kg,
                "food_kg": food_kg,
                "other_kg": other_kg,
                "total_kg": total_kg,
                "goal_kg": round(goal_kg, 2),
                "goal_delta_kg": round(total_kg - goal_kg, 2),
            }
            monthly_rows.append(row)
            monthly_totals.append({"month": row["short_label"], "month_key": key, "total": total_kg})
            monthly_by_cat.append(
                {
                    "month": row["short_label"],
                    "month_key": key,
                    "transport": transport_kg,
                    "electricity": electricity_kg,
                    "food": food_kg,
                    "other": other_kg,
                }
            )

            if previous_total is None:
                mom_deltas.append({"month": row["short_label"], "month_key": key, "delta": None})
            else:
                mom_deltas.append(
                    {
                        "month": row["short_label"],
                        "month_key": key,
                        "delta": round(total_kg - previous_total, 2),
                    }
                )
            previous_total = total_kg

        total_values = [float(row["total_kg"]) for row in monthly_rows]
        latest = monthly_rows[-1] if monthly_rows else None
        previous = monthly_rows[-2] if len(monthly_rows) >= 2 else None
        best_row = min(monthly_rows, key=lambda row: float(row["total_kg"])) if monthly_rows else None
        average_kg = round(fmean(total_values), 1) if total_values else 0.0

        if latest:
            goal_delta_kg = round(float(latest["total_kg"]) - goal_kg, 1)
            goal_direction = "under" if goal_delta_kg <= 0 else "over"
            goal_message = (
                f"{abs(goal_delta_kg):.1f} kg under your {goal_kg:.0f} kg goal"
                if goal_direction == "under"
                else f"{abs(goal_delta_kg):.1f} kg over your {goal_kg:.0f} kg goal"
            )
        else:
            goal_delta_kg = 0.0
            goal_direction = "under"
            goal_message = f"0.0 kg under your {goal_kg:.0f} kg goal"

        if previous and float(previous["total_kg"]) > 0:
            month_delta_kg = round(float(latest["total_kg"]) - float(previous["total_kg"]), 1)
            month_delta_pct = round((month_delta_kg / float(previous["total_kg"])) * 100, 1)
        elif latest:
            month_delta_kg = round(float(latest["total_kg"]), 1)
            month_delta_pct = 100.0 if month_delta_kg > 0 else 0.0
        else:
            month_delta_kg = 0.0
            month_delta_pct = 0.0

        trend_direction = "down" if month_delta_kg <= 0 else "up"
        trend_message = (
            f"↓ {abs(month_delta_pct):.1f}% vs previous month"
            if trend_direction == "down"
            else f"↑ {abs(month_delta_pct):.1f}% vs previous month"
        )

        best_streak = 0
        current_streak = 0
        for row in monthly_rows:
            if float(row["total_kg"]) < goal_kg:
                current_streak += 1
                best_streak = max(best_streak, current_streak)
            else:
                current_streak = 0

        biggest_drop: dict[str, Any] | None = None
        negative_deltas = []
        for idx in range(1, len(mom_deltas)):
            delta_value = mom_deltas[idx].get("delta")
            if delta_value is None:
                continue
            delta_value = round(_to_float(delta_value), 1)
            if delta_value < 0:
                negative_deltas.append(
                    {
                        "month_label": monthly_rows[idx]["month_label"],
                        "delta_kg": delta_value,
                        "delta_pct": round((delta_value / float(monthly_rows[idx - 1]["total_kg"])) * 100, 1)
                        if float(monthly_rows[idx - 1]["total_kg"])
                        else 0.0,
                        "previous_month_label": monthly_rows[idx - 1]["month_label"],
                    }
                )

        if negative_deltas:
            biggest_drop = min(negative_deltas, key=lambda item: item["delta_kg"])

        recent_window = total_values[-3:] if len(total_values) >= 3 else total_values[:]
        recent_average = fmean(recent_window) if recent_window else 0.0
        if latest and goal_kg:
            if latest["total_kg"] <= goal_kg and recent_average <= goal_kg and trend_direction == "down":
                forecast_status = "On track"
                forecast_note = "Latest months are staying under the monthly goal."
            elif latest["total_kg"] <= goal_kg * 1.05 and trend_direction == "down":
                forecast_status = "Improving"
                forecast_note = "The trend is easing and still close to goal."
            elif latest["total_kg"] > goal_kg or recent_average > goal_kg:
                forecast_status = "Above goal pace"
                forecast_note = "The current pace is running above the monthly goal."
            else:
                forecast_status = "Watch closely"
                forecast_note = "Small changes in the next month will matter."
        else:
            forecast_status = "Need more data"
            forecast_note = "Add a few more months to unlock a stronger forecast."

        report = {
            "period": period_key,
            "period_label": period_key.upper(),
            "period_months": month_count,
            "months_count": len(monthly_rows),
            "goal_kg": round(goal_kg, 2),
            "has_data": any(row["total_kg"] > 0 for row in monthly_rows),
            "rows": monthly_rows,
            "summary": {
                "latest_month_label": latest["month_label"] if latest else "--",
                "latest_total_kg": round(float(latest["total_kg"]) if latest else 0.0, 1),
                "average_kg": average_kg,
                "best_month_label": best_row["month_label"] if best_row else "--",
                "best_month_total_kg": round(float(best_row["total_kg"]) if best_row else 0.0, 1),
                "goal_delta_kg": goal_delta_kg,
                "goal_direction": goal_direction,
                "goal_message": goal_message,
                "month_delta_kg": round(month_delta_kg, 1),
                "month_delta_pct": round(month_delta_pct, 1),
                "trend_direction": trend_direction,
                "trend_message": trend_message,
                "best_streak": best_streak,
                "best_streak_message": f"{best_streak} month{'s' if best_streak != 1 else ''} under goal"
                if best_streak
                else "No under-goal streak yet",
                "biggest_drop": biggest_drop,
                "forecast_status": forecast_status,
                "forecast_note": forecast_note,
                "latest_recent_average": round(recent_average, 1),
            },
        }

        payload = {
            "report": report,
            "trend_data": monthly_totals,
            "breakdown_data": monthly_by_cat,
            "mom_data": mom_deltas,
            "zero_months": zero_months,
            "breakdown_has_data": any(
                (row["transport"] or 0) > 0
                or (row["electricity"] or 0) > 0
                or (row["food"] or 0) > 0
                or (row["other"] or 0) > 0
                for row in monthly_by_cat
            ),
            "mom_has_data": any(row["delta"] is not None for row in mom_deltas),
        }
        return payload
    finally:
        cursor.close()


@monthly_trends_bp.post("/log-emission")
@csrf.exempt
@login_required
def log_emission():
    payload = request.get_json(silent=True) or request.form
    log_date = payload.get("log_date")
    transport_kg = float(payload.get("transport_kg") or 0)
    food_kg = float(payload.get("food_kg") or 0)
    electricity_kg = float(payload.get("electricity_kg") or 0)

    parsed_date = datetime.strptime(str(log_date), "%Y-%m-%d").date()

    cursor = mysql.connection.cursor()
    try:
        cursor.execute(
            """
            INSERT INTO emission_logs (user_id, log_date, transport_kg, food_kg, electricity_kg)
            VALUES (%s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                transport_kg = VALUES(transport_kg),
                food_kg = VALUES(food_kg),
                electricity_kg = VALUES(electricity_kg)
            """,
            (current_user.id, parsed_date, transport_kg, food_kg, electricity_kg),
        )
        mysql.connection.commit()
    finally:
        cursor.close()

    refresh_monthly_summary(current_user.id, parsed_date.year, parsed_date.month)
    total_kg = round(transport_kg + food_kg + electricity_kg, 2)
    return jsonify({"status": "ok", "total_kg": total_kg})


@monthly_trends_bp.get("/monthly-trends")
@login_required
def monthly_trends():
    period = request.args.get("period", "6m")
    payload = _build_monthly_trends_payload(int(current_user.id), period)
    report = payload["report"]
    monthly_totals = payload.get("trend_data") or []
    monthly_by_cat = payload.get("breakdown_data") or []
    mom_deltas = payload.get("mom_data") or []
    return render_template(
        "monthly_trends.html",
        report=report,
        report_json=json.dumps(report),
        trend_data=json.dumps(monthly_totals),
        breakdown_data=json.dumps(monthly_by_cat),
        mom_data=json.dumps(mom_deltas),
        zero_months=payload["zero_months"],
        breakdown_has_data=payload["breakdown_has_data"],
        mom_has_data=payload["mom_has_data"],
        selected_period=report.get("period", "6m"),
    )


@monthly_trends_bp.get("/api/monthly-trends")
@login_required
def monthly_trends_api():
    period = request.args.get("period", "6m")
    return jsonify(_build_monthly_trends_payload(int(current_user.id), period))


@monthly_trends_bp.get("/api/dashboard/trend-widget")
@login_required
def trend_widget():
    rows = get_monthly_summaries(current_user.id)
    return jsonify(rows)
