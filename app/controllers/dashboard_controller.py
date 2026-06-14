from datetime import date, datetime, timedelta

from flask import redirect, render_template, session, url_for
from flask_login import current_user

from app.models import account_model
from app.models.reports_model import get_ai_insights

SUSTAINABILITY_BASELINE = 13.7


def landing():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.dashboard"))
    return render_template("landing.html")


def _table_exists(cursor, table_name: str) -> bool:
    cursor.execute("SHOW TABLES LIKE %s", (table_name,))
    return cursor.fetchone() is not None


def _fetch_sustainability_score(user_id: int) -> float:
    cursor = account_model.create_cursor()
    try:
        parts: list[str] = []
        params: list[int] = []

        if _table_exists(cursor, "transport_logs"):
            parts.append("SELECT COALESCE(co2_kg, 0) AS emissions_kg FROM transport_logs WHERE user_id = %s")
            params.append(user_id)

        if _table_exists(cursor, "electricity_logs"):
            parts.append("SELECT COALESCE(co2_kg, 0) AS emissions_kg FROM electricity_logs WHERE user_id = %s")
            params.append(user_id)

        if _table_exists(cursor, "meal_logs"):
            parts.append("SELECT COALESCE(total_co2, 0) AS emissions_kg FROM meal_logs WHERE user_id = %s")
            params.append(user_id)

        if _table_exists(cursor, "user_activity"):
            parts.append(
                """
                SELECT COALESCE(co2_kg, 0) AS emissions_kg
                FROM user_activity
                WHERE user_id = %s
                  AND LOWER(category) NOT IN ('transport', 'electricity', 'food')
                """
            )
            params.append(user_id)

        if not parts:
            return 100.0

        union_sql = " UNION ALL ".join(f"({part.strip()})" for part in parts)
        cursor.execute(
            f"""
            SELECT AVG(emissions_kg) AS user_avg
            FROM (
                {union_sql}
            ) AS activity_rows
            """,
            tuple(params),
        )
        row = cursor.fetchone() or {}
        user_avg = float(row.get("user_avg") or 0.0)
        if user_avg <= 0:
            return 100.0

        score = 100 - (user_avg / SUSTAINABILITY_BASELINE * 50)
        return round(max(0.0, min(100.0, score)), 1)
    finally:
        cursor.close()


def dashboard():
    uid = session.get("user_id") or current_user.id

    def table_exists(cursor, table_name: str) -> bool:
        cursor.execute("SHOW TABLES LIKE %s", (table_name,))
        return cursor.fetchone() is not None

    def fetch_sum(cursor, query: str, params: tuple) -> float:
        cursor.execute(query, params)
        row = cursor.fetchone() or {}
        return float(row.get("total") or 0.0)

    def month_window(base_date: date) -> tuple[date, date]:
        first = base_date.replace(day=1)
        if first.month == 12:
            next_month = first.replace(year=first.year + 1, month=1)
        else:
            next_month = first.replace(month=first.month + 1)
        return first, next_month

    today = date.today()
    this_month_start, next_month_start = month_window(today)
    prev_month_end = this_month_start - timedelta(days=1)
    prev_month_start, _ = month_window(prev_month_end)

    transport_kg = 0.0
    electricity_kg = 0.0
    food_kg = 0.0
    other_kg = 0.0
    month_transport_kg = 0.0
    month_electricity_kg = 0.0
    month_food_kg = 0.0
    month_other_kg = 0.0
    prev_month_total = 0.0
    daily_totals: dict[date, float] = {}

    cursor = account_model.create_cursor()
    try:
        has_transport_logs = table_exists(cursor, "transport_logs")
        has_electricity_logs = table_exists(cursor, "electricity_logs")
        has_user_activity = table_exists(cursor, "user_activity")

        if has_transport_logs:
            transport_kg = fetch_sum(
                cursor,
                """
                SELECT COALESCE(SUM(co2_kg), 0) AS total
                FROM transport_logs
                WHERE user_id = %s AND DATE(created_at) = %s
                """,
                (uid, today),
            )
            month_transport_kg = fetch_sum(
                cursor,
                """
                SELECT COALESCE(SUM(co2_kg), 0) AS total
                FROM transport_logs
                WHERE user_id = %s AND DATE(created_at) >= %s AND DATE(created_at) < %s
                """,
                (uid, this_month_start, next_month_start),
            )
            prev_month_total += fetch_sum(
                cursor,
                """
                SELECT COALESCE(SUM(co2_kg), 0) AS total
                FROM transport_logs
                WHERE user_id = %s AND DATE(created_at) >= %s AND DATE(created_at) < %s
                """,
                (uid, prev_month_start, this_month_start),
            )

            cursor.execute(
                """
                SELECT DATE(created_at) AS day_key, COALESCE(SUM(co2_kg), 0) AS total
                FROM transport_logs
                WHERE user_id = %s AND DATE(created_at) >= %s AND DATE(created_at) <= %s
                GROUP BY DATE(created_at)
                """,
                (uid, today - timedelta(days=29), today),
            )
            for row in cursor.fetchall() or []:
                day_key = row.get("day_key")
                if isinstance(day_key, datetime):
                    day_key = day_key.date()
                if day_key:
                    daily_totals[day_key] = daily_totals.get(day_key, 0.0) + float(row.get("total") or 0.0)

        if has_electricity_logs:
            electricity_kg = fetch_sum(
                cursor,
                """
                SELECT COALESCE(SUM(co2_kg), 0) AS total
                FROM electricity_logs
                WHERE user_id = %s AND DATE(logged_at) = %s
                """,
                (uid, today),
            )
            month_electricity_kg = fetch_sum(
                cursor,
                """
                SELECT COALESCE(SUM(co2_kg), 0) AS total
                FROM electricity_logs
                WHERE user_id = %s AND DATE(logged_at) >= %s AND DATE(logged_at) < %s
                """,
                (uid, this_month_start, next_month_start),
            )
            prev_month_total += fetch_sum(
                cursor,
                """
                SELECT COALESCE(SUM(co2_kg), 0) AS total
                FROM electricity_logs
                WHERE user_id = %s AND DATE(logged_at) >= %s AND DATE(logged_at) < %s
                """,
                (uid, prev_month_start, this_month_start),
            )

            cursor.execute(
                """
                SELECT DATE(logged_at) AS day_key, COALESCE(SUM(co2_kg), 0) AS total
                FROM electricity_logs
                WHERE user_id = %s AND DATE(logged_at) >= %s AND DATE(logged_at) <= %s
                GROUP BY DATE(logged_at)
                """,
                (uid, today - timedelta(days=29), today),
            )
            for row in cursor.fetchall() or []:
                day_key = row.get("day_key")
                if isinstance(day_key, datetime):
                    day_key = day_key.date()
                if day_key:
                    daily_totals[day_key] = daily_totals.get(day_key, 0.0) + float(row.get("total") or 0.0)

        if has_user_activity:
            food_kg = fetch_sum(
                cursor,
                """
                SELECT COALESCE(SUM(co2_kg), 0) AS total
                FROM user_activity
                WHERE user_id = %s
                  AND LOWER(category) = 'food'
                  AND (activity_date = %s OR (activity_date IS NULL AND DATE(created_at) = %s))
                """,
                (uid, today, today),
            )
            other_kg = fetch_sum(
                cursor,
                """
                SELECT COALESCE(SUM(co2_kg), 0) AS total
                FROM user_activity
                WHERE user_id = %s
                  AND LOWER(category) NOT IN ('food', 'transport', 'electricity')
                  AND (activity_date = %s OR (activity_date IS NULL AND DATE(created_at) = %s))
                """,
                (uid, today, today),
            )
            month_food_kg = fetch_sum(
                cursor,
                """
                SELECT COALESCE(SUM(co2_kg), 0) AS total
                FROM user_activity
                WHERE user_id = %s
                  AND LOWER(category) = 'food'
                  AND (COALESCE(activity_date, DATE(created_at)) >= %s)
                  AND (COALESCE(activity_date, DATE(created_at)) < %s)
                """,
                (uid, this_month_start, next_month_start),
            )
            month_other_kg = fetch_sum(
                cursor,
                """
                SELECT COALESCE(SUM(co2_kg), 0) AS total
                FROM user_activity
                WHERE user_id = %s
                  AND LOWER(category) NOT IN ('food', 'transport', 'electricity')
                  AND (COALESCE(activity_date, DATE(created_at)) >= %s)
                  AND (COALESCE(activity_date, DATE(created_at)) < %s)
                """,
                (uid, this_month_start, next_month_start),
            )
            prev_month_total += fetch_sum(
                cursor,
                """
                SELECT COALESCE(SUM(co2_kg), 0) AS total
                FROM user_activity
                WHERE user_id = %s
                  AND LOWER(category) NOT IN ('transport', 'electricity')
                  AND (COALESCE(activity_date, DATE(created_at)) >= %s)
                  AND (COALESCE(activity_date, DATE(created_at)) < %s)
                """,
                (uid, prev_month_start, this_month_start),
            )

            cursor.execute(
                """
                SELECT COALESCE(activity_date, DATE(created_at)) AS day_key, COALESCE(SUM(co2_kg), 0) AS total
                FROM user_activity
                WHERE user_id = %s
                  AND LOWER(category) NOT IN ('transport', 'electricity')
                  AND COALESCE(activity_date, DATE(created_at)) >= %s
                  AND COALESCE(activity_date, DATE(created_at)) <= %s
                GROUP BY COALESCE(activity_date, DATE(created_at))
                """,
                (uid, today - timedelta(days=29), today),
            )
            for row in cursor.fetchall() or []:
                day_key = row.get("day_key")
                if isinstance(day_key, datetime):
                    day_key = day_key.date()
                if day_key:
                    daily_totals[day_key] = daily_totals.get(day_key, 0.0) + float(row.get("total") or 0.0)
    finally:
        cursor.close()

    transport_kg = round(float(transport_kg or 0.0), 1)
    electricity_kg = round(float(electricity_kg or 0.0), 1)
    food_kg = round(float(food_kg or 0.0), 1)
    other_kg = round(float(other_kg or 0.0), 1)
    total_kg = round(transport_kg + electricity_kg + food_kg + other_kg, 1)

    month_total = round(month_transport_kg + month_electricity_kg + month_food_kg + month_other_kg, 1)
    pct_change_vs_last_month = 0.0
    if prev_month_total > 0:
        pct_change_vs_last_month = round(((month_total - prev_month_total) / prev_month_total) * 100, 1)
    elif month_total > 0:
        pct_change_vs_last_month = 100.0

    if pct_change_vs_last_month > 0:
        pct_change_label = f"↑ {abs(pct_change_vs_last_month):.1f}% vs last month"
    elif pct_change_vs_last_month < 0:
        pct_change_label = f"↓ {abs(pct_change_vs_last_month):.1f}% vs last month"
    else:
        pct_change_label = "No change vs last month"

    daily_goal = 10.0
    trend_dates = [today - timedelta(days=offset) for offset in range(29, -1, -1)]
    daily_emissions = [round(daily_totals.get(day_key, 0.0), 1) for day_key in trend_dates]
    days_on_target = sum(1 for value in daily_emissions if value <= daily_goal)
    peak_day_value = max(daily_emissions) if daily_emissions else 0.0
    best_day_value = min(daily_emissions) if daily_emissions else 0.0
    peak_day_index = daily_emissions.index(peak_day_value) if daily_emissions else 0
    best_day_index = daily_emissions.index(best_day_value) if daily_emissions else 0
    peak_day_label = trend_dates[peak_day_index].strftime("%b %d") if daily_emissions else today.strftime("%b %d")
    best_day_label = trend_dates[best_day_index].strftime("%b %d") if daily_emissions else today.strftime("%b %d")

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
    sustainability_score = _fetch_sustainability_score(int(uid))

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

    def build_fallback_ai_insights() -> list[dict[str, str]]:
        insights: list[dict[str, str]] = []

        if total_kg > 0:
            insights.append(
                {
                    "icon": "eco",
                    "tone": "good",
                    "message": f"{biggest_source_name} is your biggest source at {max(transport_pct, electricity_pct, food_pct, other_pct):.1f}% of this month's footprint.",
                    "detail": "Start here for the fastest wins",
                    "href": f"/footprint/{biggest_source_name.lower()}",
                }
            )

        if month_total > 0 and prev_month_total > 0:
            delta_pct = abs(pct_change_vs_last_month)
            if pct_change_vs_last_month > 0:
                insights.append(
                {
                    "icon": "warning",
                    "tone": "warn",
                    "message": f"Your monthly footprint is up {delta_pct:.1f}% vs last month.",
                    "detail": "Trim the highest source before it grows further",
                    "href": "/monthly-trends",
                }
            )
            elif pct_change_vs_last_month < 0:
                insights.append(
                {
                    "icon": "trending_down",
                    "tone": "info",
                    "message": f"You're down {delta_pct:.1f}% vs last month.",
                    "detail": "Keep the habits that are already working",
                    "href": "/monthly-trends",
                }
            )

        if days_on_target > 0:
            insights.append(
                {
                    "icon": "schedule",
                    "tone": "info",
                    "message": f"{days_on_target}/30 days are on target this month.",
                    "detail": "Consistency is improving your footprint",
                    "href": "/reports",
                }
            )

        if not insights:
            insights.append(
                {
                    "icon": "eco",
                    "tone": "good",
                    "message": "Keep logging transport, electricity, and food to unlock sharper AI insights.",
                    "detail": "The dashboard gets smarter as your footprint grows",
                    "href": "/ai/insights",
                }
            )

        return insights[:3]

    raw_ai_insights = get_ai_insights(uid, limit=3)
    ai_insights = []
    if raw_ai_insights:
        for item in raw_ai_insights[:3]:
            insight_type = str(item.get("insight_type") or "general").lower()
            icon_map = {
                "recommendation": "eco",
                "alert": "warning",
                "warning": "warning",
                "trend": "trending_down",
                "forecast": "insights",
                "general": "auto_awesome",
            }
            tone_map = {
                "recommendation": "good",
                "alert": "warn",
                "warning": "warn",
                "trend": "info",
                "forecast": "info",
                "general": "info",
            }
            ai_insights.append(
                {
                    "icon": icon_map.get(insight_type, "auto_awesome"),
                    "tone": tone_map.get(insight_type, "info"),
                    "message": str(item.get("message") or "").strip(),
                    "detail": str(item.get("insight_type") or "Insight").replace("_", " ").title(),
                    "href": {
                        "recommendation": "/ai/recommendations",
                        "alert": "/environment/alerts",
                        "warning": "/environment/alerts",
                        "trend": "/monthly-trends",
                        "forecast": "/ai/forecast",
                        "general": "/ai/insights",
                    }.get(insight_type, "/ai/insights"),
                }
            )
    else:
        ai_insights = build_fallback_ai_insights()

    return render_template(
        "dashboard/command_center.html",
        guest_mode=False,
        sustainability_score=sustainability_score,
        ai_score=sustainability_score,
        today_total_kg=total_kg,
        monthly_total_display=month_total,
        pct_change_vs_last_month=pct_change_vs_last_month,
        pct_change_label=pct_change_label,
        peak_day_value=round(float(peak_day_value), 1),
        peak_day_label=peak_day_label,
        best_day_value=round(float(best_day_value), 1),
        best_day_label=best_day_label,
        days_on_target=days_on_target,
        daily_goal=10,
        daily_emissions=daily_emissions,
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
        ai_insights=ai_insights,
    )
