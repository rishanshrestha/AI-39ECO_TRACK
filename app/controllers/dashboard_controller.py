from datetime import date

from pymysql.err import ProgrammingError
from flask import redirect, render_template, session, url_for
from flask_login import current_user

from app.models import account_model


def landing():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.dashboard"))
    return render_template("landing.html")


def dashboard():
    uid = session.get("user_id") or current_user.id
    transport_kg = 0.0
    electricity_kg = 0.0
    food_kg = 0.0
    other_kg = 0.0

    cursor = account_model.create_cursor()
    try:
        try:
            cursor.execute(
                """
                SELECT transport_kg, electricity_kg, food_kg, other_kg
                FROM personal_footprint
                WHERE user_id = %s
                  AND logged_date = %s
                LIMIT 1
                """,
                (uid, date.today()),
            )
            row = cursor.fetchone() or {}
        except ProgrammingError as exc:
            if exc.args and exc.args[0] == 1146:
                cursor.execute(
                    """
                    SELECT category, SUM(co2_kg) AS total
                    FROM user_activity
                    WHERE user_id = %s
                      AND (activity_date = CURDATE() OR (activity_date IS NULL AND DATE(created_at) = CURDATE()))
                    GROUP BY category
                    """,
                    (uid,),
                )
                rows = cursor.fetchall() or []
                row = {"transport_kg": 0.0, "electricity_kg": 0.0, "food_kg": 0.0, "other_kg": 0.0}
                for activity in rows:
                    category = (activity.get("category") or "").strip().lower()
                    amount = float(activity.get("total") or 0.0)
                    if category == "transport":
                        row["transport_kg"] += amount
                    elif category == "electricity":
                        row["electricity_kg"] += amount
                    elif category == "food":
                        row["food_kg"] += amount
                    else:
                        row["other_kg"] += amount
            else:
                raise
    finally:
        cursor.close()

    transport_kg = round(float(row.get("transport_kg") or 0.0), 1)
    electricity_kg = round(float(row.get("electricity_kg") or 0.0), 1)
    food_kg = round(float(row.get("food_kg") or 0.0), 1)
    other_kg = round(float(row.get("other_kg") or 0.0), 1)
    total_kg = round(transport_kg + electricity_kg + food_kg + other_kg, 1)

    def _pct(value: float) -> float:
        return round((value / total_kg) * 100, 1) if total_kg > 0 else 0.0

    transport_pct = _pct(transport_kg)
    electricity_pct = _pct(electricity_kg)
    food_pct = _pct(food_kg)
    other_pct = _pct(other_kg)

    sources = [
        ("Transport", transport_kg, "#1D9E75"),
        ("Electricity", electricity_kg, "#378ADD"),
        ("Food", food_kg, "#EF9F27"),
        ("Other", other_kg, "#E24B4A"),
    ]
    biggest_source_name, _, biggest_source_color = max(sources, key=lambda item: item[1])

    daily_goal = 10.0
    goal_delta = round(total_kg - daily_goal, 1)
    if goal_delta > 0:
        goal_status = f"▲ {abs(goal_delta):.1f} kg over"
        goal_status_color = "#e24b4a"
    elif goal_delta < 0:
        goal_status = f"▼ {abs(goal_delta):.1f} kg under"
        goal_status_color = "#1D9E75"
    else:
        goal_status = "On target"
        goal_status_color = "#8ab89a"

    global_avg = 13.7
    global_delta_pct = round(((total_kg - global_avg) / global_avg) * 100, 1) if global_avg > 0 else 0.0
    if global_delta_pct > 0:
        global_status = f"{abs(global_delta_pct):.1f}% above"
        global_status_color = "#e24b4a"
    elif global_delta_pct < 0:
        global_status = f"{abs(global_delta_pct):.1f}% below"
        global_status_color = "#1D9E75"
    else:
        global_status = "At average"
        global_status_color = "#8ab89a"

    return render_template(
        "dashboard/command_center.html",
        guest_mode=False,
        ai_score=78,
        monthly_total_display=312,
        pct_change_vs_last_month=-4.2,
        pct_change_label="↓ 4.2% vs last month",
        peak_day_value=14.8,
        peak_day_label="Apr 12",
        best_day_value=6.1,
        best_day_label="Apr 23",
        days_on_target=22,
        daily_goal=10,
        daily_emissions=[
            11.2, 10.8, 10.5, 10.1, 9.7, 9.3, 10.0, 9.9, 9.5, 9.2,
            8.8, 9.1, 8.9, 8.5, 8.7, 8.4, 8.2, 8.6, 8.1, 7.9,
            8.0, 7.8, 7.6, 7.9, 7.5, 7.4, 7.3, 7.2, 7.1, 7.0,
        ],
        transport_kg=transport_kg,
        electricity_kg=electricity_kg,
        food_kg=food_kg,
        other_kg=other_kg,
        total_kg=total_kg,
        transport_pct=transport_pct,
        electricity_pct=electricity_pct,
        food_pct=food_pct,
        other_pct=other_pct,
        biggest_source_name=biggest_source_name,
        biggest_source_color=biggest_source_color,
        goal_status=goal_status,
        goal_status_color=goal_status_color,
        global_status=global_status,
        global_status_color=global_status_color,
    )
