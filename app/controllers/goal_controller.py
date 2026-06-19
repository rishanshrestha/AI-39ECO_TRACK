from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from flask import render_template
from flask_login import current_user

import app.models.goal as goal_model


BADGE_DEFINITIONS: list[dict[str, str]] = [
    {
        "code": "first_log",
        "label": "First Log",
        "description": "Awarded the first time you log any transport, electricity, or food emission.",
        "icon": "military_tech",
    },
    {
        "code": "streak_7",
        "label": "7-Day Streak",
        "description": "Earned after 7 straight days at or below your daily target.",
        "icon": "local_fire_department",
    },
    {
        "code": "vegan_week",
        "label": "Vegan Week",
        "description": "Earned after 7 consecutive food-log days where every meal stayed vegan.",
        "icon": "eco",
    },
]


def _resolve_user_id(user_id: int | str | None = None) -> int:
    if user_id is not None:
        return int(user_id)
    if getattr(current_user, "is_authenticated", False):
        return int(current_user.id)
    raise ValueError("User is not authenticated.")


def _calculate_streak(activity_map: dict[date, dict[str, float]], target_kg: float) -> int:
    return goal_model._calculate_streak_from_map(activity_map, target_kg)


def _vegan_week_complete(activity_map: dict[date, dict[str, float]]) -> bool:
    today = date.today()
    for offset in range(7):
        day = today - timedelta(days=offset)
        stats = activity_map.get(day)
        food_count = int(float((stats or {}).get("food_count") or 0))
        vegan_count = int(float((stats or {}).get("vegan_food_count") or 0))
        if food_count <= 0 or vegan_count < food_count:
            return False
    return True


def _award_earned_badges(user_id: int, activity_map: dict[date, dict[str, float]], streak: int) -> None:
    existing_codes = {row["badge_code"] for row in goal_model.get_badges(user_id)}
    has_any_logs = any(float(stats.get("log_count") or 0) > 0 for stats in activity_map.values())
    to_award: list[str] = []

    if has_any_logs and "first_log" not in existing_codes:
        to_award.append("first_log")
    if streak >= 7 and "streak_7" not in existing_codes:
        to_award.append("streak_7")
    if _vegan_week_complete(activity_map) and "vegan_week" not in existing_codes:
        to_award.append("vegan_week")

    for badge_code in to_award:
        goal_model.award_badge(user_id, badge_code)


def _badge_tiles(user_id: int) -> list[dict[str, Any]]:
    earned = {row["badge_code"]: row for row in goal_model.get_badges(user_id)}
    tiles: list[dict[str, Any]] = []

    for badge in BADGE_DEFINITIONS:
        earned_row = earned.get(badge["code"])
        tiles.append(
            {
                "code": badge["code"],
                "label": badge["label"],
                "description": badge["description"],
                "icon": badge["icon"],
                "earned": earned_row is not None,
                "earned_at": earned_row.get("earned_at").isoformat(sep=" ") if earned_row and earned_row.get("earned_at") else None,
            }
        )
    return tiles


def build_progress_payload(user_id: int | str | None = None, award_badges: bool = True) -> dict[str, Any]:
    uid = _resolve_user_id(user_id)
    today = date.today()

    target_kg = goal_model.get_target(uid)
    activity_map = goal_model.get_daily_activity_map(uid)
    today_stats = activity_map.get(today, {})
    today_total_kg = float(today_stats.get("total_kg") or 0.0)
    streak = _calculate_streak(activity_map, target_kg)
    has_logs = any(float(stats.get("log_count") or 0) > 0 for stats in activity_map.values())

    if award_badges:
        _award_earned_badges(uid, activity_map, streak)

    badges = _badge_tiles(uid)
    progress_pct = round((today_total_kg / target_kg) * 100, 1) if target_kg > 0 else 0.0
    progress_width = min(progress_pct, 100.0)
    over_by = round(today_total_kg - target_kg, 1)

    if not has_logs:
        status_label = "No logs yet"
        status_tone = "neutral"
    elif over_by > 0:
        status_label = f"{abs(over_by):.1f} kg over target"
        status_tone = "danger"
    elif over_by < 0:
        status_label = f"{abs(over_by):.1f} kg under target"
        status_tone = "good"
    else:
        status_label = "Exactly on target"
        status_tone = "good"

    streak_label = "No active streak"
    if streak > 0:
        streak_label = f"{streak}-day streak"

    return {
        "target_kg": round(target_kg, 1),
        "target_value": int(round(target_kg)),
        "today_kg": round(today_total_kg, 1),
        "today_logs": int(round(float(today_stats.get("log_count") or 0.0))),
        "progress_pct": progress_pct,
        "progress_width": progress_width,
        "is_over_target": today_total_kg > target_kg,
        "status_label": status_label,
        "status_tone": status_tone,
        "streak": streak,
        "streak_label": streak_label,
        "has_logs": has_logs,
        "zero_log_note": "Zero-log days do not count toward streaks.",
        "badges": badges,
        "earned_badge_count": sum(1 for badge in badges if badge["earned"]),
        "all_badges_earned": all(badge["earned"] for badge in badges) if badges else False,
    }


def update_target(user_id: int | str | None, target_kg: Any) -> dict[str, Any]:
    uid = _resolve_user_id(user_id)
    try:
        target_number = float(target_kg)
    except (TypeError, ValueError):
        raise ValueError("Daily target must be an integer between 1 and 20 kg.")

    if not target_number.is_integer():
        raise ValueError("Daily target must be an integer between 1 and 20 kg.")

    target_value = int(target_number)

    if target_value < 1 or target_value > 20:
        raise ValueError("Daily target must be between 1 and 20 kg.")

    goal_model.set_target(uid, target_value)
    return build_progress_payload(uid, award_badges=True)


def render_goals_page(user_id: int | str | None = None):
    uid = _resolve_user_id(user_id)
    payload = build_progress_payload(uid, award_badges=False)
    return render_template("goals.html", goal=payload)
