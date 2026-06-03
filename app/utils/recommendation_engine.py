"""Rule-based emission recommendations."""
from __future__ import annotations

from datetime import date, timedelta

from app.extensions import mysql

RULES = [
    {
        "source": "transport",
        "threshold": 0.40,
        "recommendations": [
            {
                "action": "Replace 2 car trips with cycling or public transit this week.",
                "category": "Transport",
                "kg_saved": 4.8,
                "difficulty": "Easy",
            },
            {
                "action": "Combine errands into one trip instead of multiple short drives.",
                "category": "Transport",
                "kg_saved": 3.2,
                "difficulty": "Easy",
            },
            {
                "action": "Work from home one extra day per week to eliminate commute.",
                "category": "Transport",
                "kg_saved": 6.1,
                "difficulty": "Medium",
            },
        ],
    },
    {
        "source": "food",
        "threshold": 0.30,
        "recommendations": [
            {
                "action": "Swap beef meals for chicken or plant-based 3x this week.",
                "category": "Food",
                "kg_saved": 5.5,
                "difficulty": "Easy",
            },
            {
                "action": "Plan meals weekly to reduce food waste by at least 30%.",
                "category": "Food",
                "kg_saved": 2.8,
                "difficulty": "Easy",
            },
            {
                "action": "Switch to a plant-based diet 2 days per week (flexitarian).",
                "category": "Food",
                "kg_saved": 7.2,
                "difficulty": "Medium",
            },
        ],
    },
    {
        "source": "electricity",
        "threshold": 0.20,
        "recommendations": [
            {
                "action": "Set devices to sleep mode after 5 minutes of inactivity.",
                "category": "Electricity",
                "kg_saved": 1.9,
                "difficulty": "Easy",
            },
            {
                "action": "Shift high-energy appliance use (washer/dishwasher) to off-peak hours.",
                "category": "Electricity",
                "kg_saved": 2.4,
                "difficulty": "Easy",
            },
            {
                "action": "Replace top 3 most-used lights with LED bulbs this month.",
                "category": "Electricity",
                "kg_saved": 3.1,
                "difficulty": "Medium",
            },
        ],
    },
]


def _create_cursor():
    return mysql.connection.cursor()


def _fetch_breakdown_rows(user_id: int, use_yesterday: bool) -> list[dict]:
    cursor = _create_cursor()
    try:
        if use_yesterday:
            date_filter = "log_date = DATE_SUB(CURDATE(), INTERVAL 1 DAY)"
        else:
            date_filter = "log_date = CURDATE()"

        cursor.execute(
            f"""
            SELECT 'transport' AS source, SUM(COALESCE(transport_kg, 0)) AS total_kg
            FROM emission_logs
            WHERE user_id = %s AND {date_filter}
            UNION ALL
            SELECT 'food' AS source, SUM(COALESCE(food_kg, 0)) AS total_kg
            FROM emission_logs
            WHERE user_id = %s AND {date_filter}
            UNION ALL
            SELECT 'electricity' AS source, SUM(COALESCE(electricity_kg, 0)) AS total_kg
            FROM emission_logs
            WHERE user_id = %s AND {date_filter}
            UNION ALL
            SELECT 'other' AS source,
                   SUM(GREATEST(
                       COALESCE(total_kg, 0)
                       - (COALESCE(transport_kg, 0) + COALESCE(food_kg, 0) + COALESCE(electricity_kg, 0)),
                       0
                   )) AS total_kg
            FROM emission_logs
            WHERE user_id = %s AND {date_filter}
            """,
            (user_id, user_id, user_id, user_id),
        )
        return cursor.fetchall() or []
    finally:
        cursor.close()


def get_daily_emission_breakdown(user_id: int) -> dict | None:
    rows = _fetch_breakdown_rows(user_id, use_yesterday=False)
    breakdown_date = date.today()

    if not rows:
        rows = _fetch_breakdown_rows(user_id, use_yesterday=True)
        breakdown_date = date.today() - timedelta(days=1)

    if not rows:
        return None

    total_kg = 0.0
    by_source = {}
    for row in rows:
        source = (row.get("source") or "").strip().lower()
        if not source:
            continue
        kg = float(row.get("total_kg") or 0.0)
        by_source[source] = by_source.get(source, 0.0) + kg
        total_kg += kg

    if total_kg <= 0:
        return None

    breakdown = {}
    for source in ("transport", "food", "electricity", "other"):
        kg = float(by_source.get(source, 0.0))
        pct = (kg / total_kg) if total_kg > 0 else 0.0
        breakdown[source] = {"kg": round(kg, 1), "pct": round(pct, 3)}

    for source, kg in by_source.items():
        if source not in breakdown:
            pct = (kg / total_kg) if total_kg > 0 else 0.0
            breakdown[source] = {"kg": round(kg, 1), "pct": round(pct, 3)}

    return {
        "total_kg": round(total_kg, 1),
        "date": breakdown_date.isoformat(),
        "breakdown": breakdown,
    }


def apply_threshold_rules(breakdown: dict | None) -> list[dict]:
    if not breakdown:
        return []

    triggered = []
    for rule in RULES:
        source = rule["source"]
        pct = breakdown.get("breakdown", {}).get(source, {}).get("pct", 0)
        if pct >= rule["threshold"]:
            best_rec = max(rule["recommendations"], key=lambda item: item.get("kg_saved", 0))
            triggered.append(
                {
                    **best_rec,
                    "source": source,
                    "source_pct": round(pct * 100, 1),
                    "source_kg": breakdown["breakdown"][source]["kg"],
                    "why": (
                        f"{source.title()} is {round(pct * 100, 1)}% of today "
                        f"— above the {round(rule['threshold'] * 100, 1)}% threshold."
                    ),
                }
            )

    triggered.sort(key=lambda item: item.get("kg_saved", 0), reverse=True)
    return triggered[:3]


def _count_triggered_rules(breakdown: dict | None) -> int:
    if not breakdown:
        return 0

    count = 0
    for rule in RULES:
        source = rule["source"]
        pct = breakdown.get("breakdown", {}).get(source, {}).get("pct", 0)
        if pct >= rule["threshold"]:
            count += 1
    return count


def get_recommendations(user_id: int) -> dict:
    breakdown = get_daily_emission_breakdown(user_id)
    recommendations = apply_threshold_rules(breakdown)
    triggered_count = _count_triggered_rules(breakdown)

    return {
        "recommendations": recommendations,
        "breakdown": breakdown,
        "has_data": breakdown is not None,
        "triggered_count": triggered_count,
    }
