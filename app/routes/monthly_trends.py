from __future__ import annotations

import json
from datetime import datetime

from flask import Blueprint, jsonify, render_template, request
from flask_login import current_user, login_required

from app.extensions import csrf, mysql
from app.models.monthly_trends import build_monthly_trends_report, get_monthly_summaries, refresh_monthly_summary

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
    period = request.args.get("period", "6m")
    report = build_monthly_trends_report(int(current_user.id), period)
    return render_template(
        "monthly_trends.html",
        report=report,
        report_json=json.dumps(report, default=str),
        selected_period=report.get("period", "6m"),
    )


@monthly_trends_bp.get("/api/monthly-trends")
@login_required
def monthly_trends_api():
    period = request.args.get("period", "6m")
    return jsonify(build_monthly_trends_report(int(current_user.id), period))


@monthly_trends_bp.get("/api/dashboard/trend-widget")
@login_required
def trend_widget():
    rows = get_monthly_summaries(current_user.id)
    return jsonify(rows)
