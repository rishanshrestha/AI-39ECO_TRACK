"""Rule-based emission recommendations."""
from __future__ import annotations

from datetime import date, timedelta

from app.models.carbon_footprint import get_monthly_footprint_summary
from app.extensions import mysql

RULES = [
    {
        "source": "transport",
        "threshold": 0.40,
        "recommendations": [
            {
                "action": "Try leaving the car at home twice this week - cycling or hopping on transit could save you {kg} kg CO2 in just 7 days.",
                "category": "Transport",
                "kg_saved": 4.8,
                "difficulty": "Easy",
            },
            {
                "action": "Combining your errands into one trip is one of the easiest wins - less driving, same results, big CO2 savings.",
                "category": "Transport",
                "kg_saved": 3.2,
                "difficulty": "Easy",
            },
            {
                "action": "One work-from-home day a week quietly eliminates your commute emissions - worth a conversation with your manager.",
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
                "action": "Two plant-based dinners a week is one of the highest-impact swaps you can make - meals you'll actually enjoy.",
                "category": "Food",
                "kg_saved": 5.5,
                "difficulty": "Easy",
            },
            {
                "action": "Swapping beef for chicken or tofu just 3 times a week makes a surprisingly big dent in your food footprint.",
                "category": "Food",
                "kg_saved": 2.8,
                "difficulty": "Easy",
            },
            {
                "action": "Planning meals for the week ahead cuts waste and CO2 - a 30-minute habit that pays off all week.",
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
                "action": "Shifting your washer and dishwasher to run overnight uses cleaner grid energy and costs less too.",
                "category": "Electricity",
                "kg_saved": 1.9,
                "difficulty": "Easy",
            },
            {
                "action": "Devices on standby silently drain power 24/7 - a smart plug on your setup fixes this automatically.",
                "category": "Electricity",
                "kg_saved": 2.4,
                "difficulty": "Easy",
            },
            {
                "action": "Switching your top 3 lights to LED is a one-time 10-minute job that keeps saving for years.",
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


def _build_monthly_breakdown(user_id: int) -> dict | None:
    summary = get_monthly_footprint_summary(user_id)
    if not summary:
        return None

    transport_kg = float(summary.get("transport_co2") or 0.0)
    electricity_kg = float(summary.get("electricity_co2") or 0.0)
    food_kg = float(summary.get("food_co2") or 0.0)
    total_kg = float(summary.get("total_co2") or (transport_kg + electricity_kg + food_kg))

    if total_kg <= 0:
        return None

    breakdown = {}
    for source, kg in (
        ("transport", transport_kg),
        ("electricity", electricity_kg),
        ("food", food_kg),
    ):
        breakdown[source] = {
            "kg": round(kg, 1),
            "pct": round((kg / total_kg) if total_kg > 0 else 0.0, 3),
        }

    return {
        "total_kg": round(total_kg, 1),
        "date": summary.get("month_year") or date.today().isoformat(),
        "scope": "month",
        "breakdown": breakdown,
    }


def get_daily_emission_breakdown(user_id: int) -> dict | None:
    breakdown = _build_monthly_breakdown(user_id)
    if breakdown:
        return breakdown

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
        "scope": "day",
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
                        f"Your {source} emissions made up {round(pct * 100, 1)}% of your monthly total "
                        f"- that's above the {round(rule['threshold'] * 100, 1)}% guideline where action has real impact."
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
        "scope_label": "this month" if breakdown and breakdown.get("scope") == "month" else "today",
    }
