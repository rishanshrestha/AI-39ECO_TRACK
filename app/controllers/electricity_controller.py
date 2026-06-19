from datetime import date

from flask import Blueprint, jsonify, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required

from app.controllers import alerts_controller
from app.controllers import goal_controller
from app.models.monthly_trends import refresh_monthly_summary
from app.utils.extensions import get_db_connection
from app.utils.eco_tips_service import invalidate_tips_cache


electricity_bp = Blueprint("electricity", __name__, url_prefix="/footprint")

APPLIANCE_ICONS = {
    "Lighting": "💡",
    "AC/Heater": "❄️",
    "Computer": "🖥️",
    "Television": "📺",
    "Washing Machine": "🧺",
    "Cooking": "🔥",
    "Refrigerator": "🧊",
    "Water Heater": "🚿",
    "Custom": "⚡",
}

DEFAULT_GRID_SOURCES = [
    ("Nepal Grid", 0.04),
    ("Hydropower", 0.01),
    ("Solar", 0.0),
    ("Diesel Generator", 0.78),
]


def _get_user_id() -> int | None:
    # Prefer Flask-Login identity, then fall back to legacy session storage.
    user_id = current_user.get_id() if getattr(current_user, "is_authenticated", False) else None
    if not user_id:
        user_id = session.get("user_id")
    try:
        return int(user_id)
    except (TypeError, ValueError):
        return None


def _ensure_electricity_tables(cursor, conn) -> None:
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS electricity_logs (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT NOT NULL,
            appliance_name VARCHAR(100) NOT NULL,
            power_watts INT NOT NULL,
            duration_hours DECIMAL(8,2) NOT NULL,
            num_units INT NOT NULL DEFAULT 1,
            grid_source VARCHAR(100) NOT NULL,
            grid_factor DECIMAL(8,4) NOT NULL,
            energy_kwh DECIMAL(10,4) NOT NULL,
            co2_kg DECIMAL(10,4) NOT NULL,
            logged_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            INDEX idx_electricity_logs_user_logged (user_id, logged_at),
            CONSTRAINT fk_electricity_logs_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        )
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS grid_sources (
            id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(100) NOT NULL UNIQUE,
            co2_factor DECIMAL(8,4) NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    cursor.executemany(
        "INSERT IGNORE INTO grid_sources (name, co2_factor) VALUES (%s, %s)",
        DEFAULT_GRID_SOURCES,
    )
    conn.commit()


@electricity_bp.get("/electricity")
@login_required
def electricity_home():
    user_id = _get_user_id()
    if not user_id:
        return redirect(url_for("auth.login"))

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        _ensure_electricity_tables(cursor, conn)

        cursor.execute(
            """
            SELECT COALESCE(SUM(co2_kg), 0) AS today_co2
            FROM electricity_logs
            WHERE user_id=%s AND DATE(logged_at)=CURDATE()
            """,
            (user_id,),
        )
        today_co2 = float((cursor.fetchone() or {}).get("today_co2") or 0)

        cursor.execute(
            """
            SELECT COALESCE(SUM(energy_kwh), 0) AS monthly_kwh
            FROM electricity_logs
            WHERE user_id=%s AND MONTH(logged_at)=MONTH(CURDATE())
            """,
            (user_id,),
        )
        monthly_kwh = float((cursor.fetchone() or {}).get("monthly_kwh") or 0)

        cursor.execute(
            """
            SELECT COALESCE(SUM(co2_kg), 0) AS monthly_co2
            FROM electricity_logs
            WHERE user_id=%s AND MONTH(logged_at)=MONTH(CURDATE())
            """,
            (user_id,),
        )
        monthly_co2 = float((cursor.fetchone() or {}).get("monthly_co2") or 0)

        cursor.execute(
            """
            SELECT appliance_name, SUM(co2_kg) AS total
            FROM electricity_logs
            WHERE user_id=%s AND MONTH(logged_at)=MONTH(CURDATE())
            GROUP BY appliance_name
            ORDER BY total DESC
            """,
            (user_id,),
        )
        raw_chart = cursor.fetchall() or []
        chart_total = sum(float(row.get("total") or 0) for row in raw_chart)
        chart_data = []
        for row in raw_chart:
            appliance_name = row.get("appliance_name") or "Unknown"
            total = float(row.get("total") or 0)
            percentage = (total / chart_total * 100) if chart_total else 0
            chart_data.append(
                {
                    "appliance_name": appliance_name,
                    "total": round(total, 3),
                    "percentage": round(percentage, 1),
                }
            )

        cursor.execute(
            """
            SELECT *
            FROM electricity_logs
            WHERE user_id=%s
            ORDER BY logged_at DESC
            LIMIT 10
            """,
            (user_id,),
        )
        activity_logs = cursor.fetchall() or []

        cursor.execute("SELECT * FROM grid_sources ORDER BY co2_factor ASC")
        grid_sources = cursor.fetchall() or []
    finally:
        cursor.close()
        conn.close()

    return render_template(
        "footprint/electricity.html",
        today_co2=round(today_co2, 3),
        total_kwh_logged=round(monthly_kwh, 3),
        monthly_estimate=round(monthly_co2, 3),
        chart_data=chart_data,
        activity_logs=activity_logs,
        grid_sources=grid_sources,
        appliance_icons=APPLIANCE_ICONS,
    )


@electricity_bp.post("/electricity/calculate")
@login_required
def electricity_calculate():
    body = request.get_json(silent=True) or {}

    try:
        watts = float(body.get("watts", 0))
        hours = float(body.get("hours", 0))
        units = int(body.get("units", 1))
        grid_factor = float(body.get("grid_factor", 0))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid input values"}), 400

    if watts <= 0 or hours <= 0 or units <= 0 or grid_factor < 0:
        return jsonify({"error": "Please provide valid positive values"}), 400

    energy_kwh = (watts * hours * units) / 1000
    co2_kg = energy_kwh * grid_factor
    monthly_estimate = co2_kg * 30

    return jsonify(
        {
            "energy_kwh": round(energy_kwh, 4),
            "co2_kg": round(co2_kg, 4),
            "monthly_estimate": round(monthly_estimate, 4),
        }
    )


@electricity_bp.post("/electricity/log")
@login_required
def electricity_log():
    user_id = _get_user_id()
    if not user_id:
        return redirect(url_for("auth.login"))

    appliance_name = request.form.get("appliance_name", "").strip() or "Custom"
    grid_source = request.form.get("grid_source", "Nepal Grid").strip() or "Nepal Grid"

    try:
        power_watts = int(float(request.form.get("power_watts", 0)))
        duration_hours = float(request.form.get("duration_hours", 0))
        num_units = int(request.form.get("num_units", 1))
        grid_factor = float(request.form.get("grid_factor", 0.04))
        energy_kwh = float(request.form.get("energy_kwh", 0))
        co2_kg = float(request.form.get("co2_kg", 0))
    except (TypeError, ValueError):
        return redirect(url_for("electricity.electricity_home"))

    if power_watts <= 0 or duration_hours <= 0 or num_units <= 0:
        return redirect(url_for("electricity.electricity_home"))

    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        _ensure_electricity_tables(cursor, conn)

        cursor.execute(
            """
            INSERT INTO electricity_logs
                (user_id, appliance_name, power_watts, duration_hours, num_units,
                 grid_source, grid_factor, energy_kwh, co2_kg)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                user_id,
                appliance_name,
                power_watts,
                duration_hours,
                num_units,
                grid_source,
                grid_factor,
                energy_kwh,
                co2_kg,
            ),
        )
        conn.commit()
    finally:
        cursor.close()
        conn.close()

    try:
        alerts_controller.check_and_generate_alerts(user_id)
    except Exception:
        pass

    try:
        invalidate_tips_cache(user_id)
    except Exception:
        pass

    try:
        today = date.today()
        refresh_monthly_summary(user_id, today.year, today.month)
    except Exception:
        pass

    try:
        goal_controller.build_progress_payload(user_id, award_badges=True)
    except Exception:
        pass

    return redirect(url_for("electricity.electricity_home"))
