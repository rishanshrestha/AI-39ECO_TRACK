from flask import redirect, render_template, session, url_for
from flask_login import current_user

from app.models import account_model
from app.utils.dashboard_metrics import DashboardMetricsService


dashboard_metrics_service = DashboardMetricsService(account_model)


def landing():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.dashboard"))
    return render_template("landing.html")


def dashboard():
    uid = session.get("user_id") or current_user.id
    totals = dashboard_metrics_service.get_daily_footprint_totals(uid)
    total_kg = round(totals["transport_kg"] + totals["electricity_kg"] + totals["food_kg"] + totals["other_kg"], 1)
    global_avg = dashboard_metrics_service.get_global_average()
    dashboard_context = dashboard_metrics_service.build_dashboard_context(totals, total_kg, global_avg)

    ai_score = dashboard_metrics_service.calculate_ai_score(
        total_kg,
        totals["transport_kg"],
        totals["electricity_kg"],
        totals["food_kg"],
        totals["other_kg"],
        dashboard_context["daily_goal"],
        global_avg,
    )

    return render_template(
        "dashboard/command_center.html",
        guest_mode=False,
        ai_score=ai_score,
        monthly_total_display=312,
        pct_change_vs_last_month=-4.2,
        pct_change_label="↓ 4.2% vs last month",
        peak_day_value=14.8,
        peak_day_label="Apr 12",
        best_day_value=6.1,
        best_day_label="Apr 23",
        days_on_target=22,
        daily_goal=dashboard_context["daily_goal"],
        daily_emissions=[
            11.2, 10.8, 10.5, 10.1, 9.7, 9.3, 10.0, 9.9, 9.5, 9.2,
            8.8, 9.1, 8.9, 8.5, 8.7, 8.4, 8.2, 8.6, 8.1, 7.9,
            8.0, 7.8, 7.6, 7.9, 7.5, 7.4, 7.3, 7.2, 7.1, 7.0,
        ],
        transport_kg=totals["transport_kg"],
        electricity_kg=totals["electricity_kg"],
        food_kg=totals["food_kg"],
        other_kg=totals["other_kg"],
        total_kg=total_kg,
        transport_pct=dashboard_context["transport_pct"],
        electricity_pct=dashboard_context["electricity_pct"],
        food_pct=dashboard_context["food_pct"],
        other_pct=dashboard_context["other_pct"],
        biggest_source_name=dashboard_context["biggest_source_name"],
        biggest_source_color=dashboard_context["biggest_source_color"],
        goal_status=dashboard_context["goal_status"],
        goal_status_color=dashboard_context["goal_status_color"],
        global_status=dashboard_context["global_status"],
        global_status_color=dashboard_context["global_status_color"],
        global_avg=global_avg,
    )
