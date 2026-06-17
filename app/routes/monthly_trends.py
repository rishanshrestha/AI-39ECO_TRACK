from datetime import datetime

from flask import Blueprint, jsonify, render_template, request
from flask_login import current_user, login_required

from app.extensions import csrf, mysql
from app.models.monthly_trends import get_monthly_summaries, refresh_monthly_summary

monthly_trends_bp = Blueprint("monthly_trends", __name__)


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
    rows = get_monthly_summaries(current_user.id)
    months_count = len(rows)
    has_mom_data = months_count >= 2
    has_limited_data = months_count <= 1
    deltas = []
    for idx in range(1, len(rows)):
        delta = round(rows[idx]["total_kg"] - rows[idx - 1]["total_kg"], 2)
        deltas.append(delta)

    avg_6m = round(sum(row["total_kg"] for row in rows) / len(rows), 1) if rows else 0.0
    best = min(rows, key=lambda row: row["total_kg"]) if rows else None
    current = rows[-1] if rows else None
    goal_value = float(current["goal_kg"]) if current else 0.0
    goal_display = int(goal_value) if float(goal_value).is_integer() else round(goal_value, 1)
    goal_delta = round(abs(float(current["total_kg"]) - goal_value), 1) if current else 0.0
    goal_is_under = bool(current and float(current["total_kg"]) <= goal_value)
    goal_subtitle = (
        f"{goal_delta:.1f} kg under your {goal_display} kg goal"
        if goal_is_under
        else f"{goal_delta:.1f} kg over your {goal_display} kg goal"
    )

    return render_template(
        "monthly_trends.html",
        rows=rows,
        deltas=deltas,
        best=best,
        current=current,
        avg_6m=avg_6m,
        months_count=months_count,
        has_mom_data=has_mom_data,
        has_limited_data=has_limited_data,
        goal_subtitle=goal_subtitle,
        goal_is_under=goal_is_under,
    )


@monthly_trends_bp.get("/api/dashboard/trend-widget")
@login_required
def trend_widget():
    rows = get_monthly_summaries(current_user.id)
    return jsonify(rows)
