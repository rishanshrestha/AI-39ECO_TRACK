from flask import redirect, render_template, url_for
from flask_login import current_user

from app.models import account_model


def landing():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.dashboard"))
    return render_template("landing.html")


def dashboard():
    category_breakdown = {
        "Transport": 0.0,
        "Electricity": 0.0,
        "Food": 0.0,
        "Other": 0.0,
    }
    cursor = account_model.create_cursor()
    try:
        cursor.execute(
            """
            SELECT category, SUM(co2_kg) AS total
            FROM user_activity
            WHERE user_id = %s
              AND (activity_date = CURDATE() OR (activity_date IS NULL AND DATE(created_at) = CURDATE()))
            GROUP BY category
            """,
            (current_user.id,),
        )
        rows = cursor.fetchall() or []
    finally:
        cursor.close()

    for row in rows:
        category = (row.get("category") or "").strip()
        total = float(row.get("total") or 0)
        if category in category_breakdown:
            category_breakdown[category] += total
        else:
            category_breakdown["Other"] += total

    category_total = sum(category_breakdown.values())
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
        category_breakdown=category_breakdown,
        category_total=category_total,
    )
