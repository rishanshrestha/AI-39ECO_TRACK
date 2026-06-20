from __future__ import annotations

from datetime import date, datetime, timedelta
from urllib.parse import urlencode

from flask import render_template, request, session
from flask_login import current_user, login_required

from app.models.reports_model import (
    build_monthly_trends,
    compute_report_stats,
    enrich_logs_with_status,
    get_activity_logs,
    get_ai_insights,
    get_daily_goal,
)

ALLOWED_RANGES = {7, 30, 90}
PER_PAGE = 20


def _safe_int(value: str | None, default: int) -> int:
    try:
        return int(value or default)
    except (TypeError, ValueError):
        return default


def _resolve_date_range() -> tuple[date, date, str, str, str, str]:
    """Return start/end dates and selection metadata for template/query reuse."""
    today = date.today()
    from_raw = (request.args.get("from") or "").strip()
    to_raw = (request.args.get("to") or "").strip()

    if from_raw and to_raw:
        try:
            start_date = datetime.strptime(from_raw, "%Y-%m-%d").date()
            end_date = datetime.strptime(to_raw, "%Y-%m-%d").date()
        except ValueError:
            start_date = today - timedelta(days=29)
            end_date = today
            from_raw = ""
            to_raw = ""
        else:
            if start_date > end_date:
                start_date, end_date = end_date, start_date
            return start_date, end_date, "custom", from_raw, to_raw, urlencode({"from": from_raw, "to": to_raw})

    selected_range = _safe_int(request.args.get("range"), 30)
    if selected_range not in ALLOWED_RANGES:
        selected_range = 30

    end_date = today
    start_date = today - timedelta(days=selected_range - 1)
    return start_date, end_date, str(selected_range), "", "", urlencode({"range": selected_range})


def _fmt_date(value: date | datetime) -> str:
    value_date = value.date() if isinstance(value, datetime) else value
    return value_date.strftime("%b %d, %Y")


def _coerce_date(value: object) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value)
    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return date.today()


def _status_label(status: str) -> str:
    return {"under": "Under", "near": "Near", "over": "Over"}.get(status, "Under")


@login_required
def reports_page():
    user_id = int(current_user.id)
    start_date, end_date, selected_range, from_raw, to_raw, export_query = _resolve_date_range()
    page = max(_safe_int(request.args.get("page"), 1), 1)

    logs = get_activity_logs(user_id, start_date, end_date)
    daily_limit = get_daily_goal(user_id)
    insights = get_ai_insights(user_id, limit=5)

    stats = compute_report_stats(logs, daily_limit, start_date, end_date)
    enriched_logs = enrich_logs_with_status(logs, daily_limit)
    monthly_trends = build_monthly_trends(logs, daily_limit)

    total_logs = len(enriched_logs)
    total_pages = max((total_logs + PER_PAGE - 1) // PER_PAGE, 1)
    page = min(page, total_pages)
    page_start = (page - 1) * PER_PAGE
    page_end = page_start + PER_PAGE
    page_logs = enriched_logs[page_start:page_end]

    for row in page_logs:
        logged_at = row.get("logged_at")
        if isinstance(logged_at, datetime):
            row["logged_at_display"] = logged_at.strftime("%b %d, %Y")
        else:
            row["logged_at_display"] = _fmt_date(_coerce_date(logged_at))
        row["status_label"] = _status_label(str(row.get("status") or "under"))

    for insight in insights:
        created_at = insight.get("created_at")
        if isinstance(created_at, datetime):
            insight["created_at_display"] = created_at.strftime("%b %d, %Y")
        else:
            insight["created_at_display"] = "-"

    peak_day = stats["peak_day"]
    best_day = stats["best_day"]
    peak_day["date_display"] = _fmt_date(peak_day["date"])
    best_day["date_display"] = _fmt_date(best_day["date"])

    goal_total = daily_limit * stats["total_days"]
    breakdown_rows = []
    for category, values in stats["breakdown"].items():
        kg = float(values["kg"])
        if kg > goal_total:
            goal_status = "Over"
        elif kg > goal_total * 0.8:
            goal_status = "Near"
        else:
            goal_status = "Under"
        breakdown_rows.append(
            {
                "category": category,
                "kg": round(kg, 2),
                "pct": round(float(values["pct"]), 2),
                "goal_status": goal_status,
            }
        )

    pagination_query = {"page": page, "range": selected_range}
    if selected_range == "custom":
        pagination_query = {"page": page, "from": from_raw, "to": to_raw}

    prev_query = pagination_query.copy()
    prev_query["page"] = max(page - 1, 1)
    next_query = pagination_query.copy()
    next_query["page"] = min(page + 1, total_pages)

    username = (
        session.get("username")
        or session.get("user_name")
        or getattr(current_user, "username", None)
        or getattr(current_user, "name", None)
        or "user"
    )

    return render_template(
        "reports/index.html",
        start_date=start_date,
        end_date=end_date,
        start_date_display=_fmt_date(start_date),
        end_date_display=_fmt_date(end_date),
        selected_range=selected_range,
        from_date=from_raw,
        to_date=to_raw,
        stats=stats,
        breakdown_rows=breakdown_rows,
        daily_limit=round(daily_limit, 2),
        logs=page_logs,
        has_logs=bool(enriched_logs),
        page=page,
        total_pages=total_pages,
        prev_page_query=urlencode(prev_query),
        next_page_query=urlencode(next_query),
        monthly_trends=monthly_trends,
        ai_insights=insights,
        export_query=export_query,
        username=username,
    )
