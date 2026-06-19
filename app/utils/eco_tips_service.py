"""Service for generating and caching AI eco tips."""
from __future__ import annotations

import json
import hashlib
import re
from typing import Any

from google import genai
from flask import current_app

from app.extensions import mysql
from app.models.carbon_footprint import get_monthly_footprint_summary

FALLBACK_TIPS = [
    {
        "tip": "Swap two short car trips for walking or cycling.",
        "kg_saved_per_week": 3.2,
        "difficulty": "Easy",
    },
    {
        "tip": "Lower AC or heating by 1C and shorten use by 30 minutes daily.",
        "kg_saved_per_week": 5.1,
        "difficulty": "Medium",
    },
    {
        "tip": "Plan two plant-based dinners instead of meat-heavy meals.",
        "kg_saved_per_week": 4.0,
        "difficulty": "Easy",
    },
]

TIPS_SIGNATURE_VERSION = "2"


def _create_cursor():
    return mysql.connection.cursor()


def _commit() -> None:
    mysql.connection.commit()


def _get_emission_columns(cursor) -> set[str]:
    cursor.execute("SHOW COLUMNS FROM emission_logs")
    return {row["Field"] for row in (cursor.fetchall() or [])}


def _resolve_date_column(columns: set[str]) -> str | None:
    for candidate in ("logged_at", "log_date", "created_at", "date"):
        if candidate in columns:
            return candidate
    return None


def get_top_emission_source(user_id: int) -> dict:
    cursor = _create_cursor()
    try:
        columns = _get_emission_columns(cursor)
        date_column = _resolve_date_column(columns)
        if not date_column:
            return {"source": "general", "kg": 0}

        if "source" in columns and "kg_co2" in columns:
            cursor.execute(
                f"""
                SELECT source, SUM(kg_co2) AS total_kg
                FROM emission_logs
                WHERE user_id = %s AND {date_column} >= DATE_SUB(NOW(), INTERVAL 30 DAY)
                GROUP BY source
                ORDER BY total_kg DESC
                LIMIT 1
                """,
                (user_id,),
            )
            row = cursor.fetchone()
            if row and row.get("total_kg") is not None:
                return {"source": row.get("source") or "general", "kg": float(row["total_kg"] or 0)}

        source_columns = []
        for column, label in (
            ("transport_kg", "transport"),
            ("electricity_kg", "electricity"),
            ("food_kg", "food"),
            ("other_kg", "other"),
        ):
            if column in columns:
                source_columns.append((column, label))

        if source_columns:
            union_queries = " UNION ALL ".join(
                (
                    f"SELECT '{label}' AS source, SUM({column}) AS total_kg "
                    f"FROM emission_logs WHERE user_id = %s AND {date_column} >= DATE_SUB(NOW(), INTERVAL 30 DAY)"
                )
                for column, label in source_columns
            )
            cursor.execute(
                f"SELECT source, total_kg FROM ({union_queries}) AS totals ORDER BY total_kg DESC LIMIT 1",
                (user_id,) * len(source_columns),
            )
            row = cursor.fetchone()
            if row and row.get("total_kg") is not None:
                return {"source": row.get("source") or "general", "kg": float(row["total_kg"] or 0)}

        return {"source": "general", "kg": 0}
    finally:
        cursor.close()


def _normalize_tips(raw_tips: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_tips, list) or len(raw_tips) != 3:
        raise ValueError("Invalid tips payload")

    normalized = []
    for tip in raw_tips:
        if not isinstance(tip, dict):
            raise ValueError("Tip must be object")
        tip_text = str(tip.get("tip", "")).strip()[:140]
        if not tip_text:
            raise ValueError("Missing tip text")
        kg_saved = float(tip.get("kg_saved_per_week", 0) or 0)
        difficulty = str(tip.get("difficulty", "Easy")).strip().title()
        if difficulty not in {"Easy", "Medium", "Hard"}:
            difficulty = "Easy"
        normalized.append(
            {
                "tip": tip_text,
                "kg_saved_per_week": kg_saved,
                "difficulty": difficulty,
            }
        )
    return normalized


def _extract_json_array(text: str) -> list[dict[str, Any]]:
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)

    start = cleaned.find("[")
    end = cleaned.rfind("]")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("No JSON array found in model response")

    payload = cleaned[start : end + 1]
    return json.loads(payload)


def _footprint_snapshot(user_id: int) -> dict[str, Any]:
    summary = get_monthly_footprint_summary(user_id)
    source_info = get_top_emission_source(user_id)
    total = float(summary.get("total_co2") or 0.0)
    transport = float(summary.get("transport_co2") or 0.0)
    electricity = float(summary.get("electricity_co2") or 0.0)
    food = float(summary.get("food_co2") or 0.0)
    daily_avg = float(summary.get("daily_avg") or 0.0)
    daily_goal = float(summary.get("daily_goal") or 0.0)
    return {
        "month_year": summary.get("month_year") or "",
        "city": summary.get("city") or "Kathmandu",
        "total_co2": round(total, 2),
        "transport_co2": round(transport, 2),
        "electricity_co2": round(electricity, 2),
        "food_co2": round(food, 2),
        "daily_avg": round(daily_avg, 2),
        "daily_goal": round(daily_goal, 2),
        "monthly_target": round(float(summary.get("monthly_target") or 0.0), 2),
        "biggest_source": str(summary.get("biggest_source") or source_info.get("source") or "general"),
        "biggest_value": round(float(summary.get("biggest_value") or source_info.get("kg") or 0.0), 2),
        "days_on_target": int(summary.get("days_on_target") or 0),
        "total_days": int(summary.get("total_days") or 0),
    }


def _alert_context(user_id: int) -> dict[str, Any]:
    cursor = _create_cursor()
    try:
        cursor.execute("SHOW TABLES LIKE 'alerts'")
        if not cursor.fetchone():
            return {
                "total": 0,
                "unread": 0,
                "high_severity": 0,
                "resolved": 0,
                "top_categories": [],
                "recent_alerts": [],
                "latest_aqi": None,
            }

        cursor.execute(
            """
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN is_read = FALSE THEN 1 ELSE 0 END) AS unread,
                SUM(CASE WHEN severity = 'high' AND is_read = FALSE THEN 1 ELSE 0 END) AS high_severity,
                SUM(CASE WHEN is_resolved = TRUE THEN 1 ELSE 0 END) AS resolved
            FROM alerts
            WHERE user_id = %s
              AND created_at >= (NOW() - INTERVAL 7 DAY)
            """,
            (user_id,),
        )
        counts = cursor.fetchone() or {}

        cursor.execute(
            """
            SELECT category, COUNT(*) AS total
            FROM alerts
            WHERE user_id = %s
              AND created_at >= (NOW() - INTERVAL 7 DAY)
            GROUP BY category
            ORDER BY total DESC, category ASC
            LIMIT 3
            """,
            (user_id,),
        )
        top_categories = [
            {"category": row.get("category"), "count": int(row.get("total") or 0)}
            for row in (cursor.fetchall() or [])
        ]

        cursor.execute(
            """
            SELECT title, severity, category, source, created_at
            FROM alerts
            WHERE user_id = %s
              AND category IN ('transport', 'electricity', 'food', 'aqi', 'emission')
            ORDER BY CASE severity
                WHEN 'high' THEN 1
                WHEN 'medium' THEN 2
                WHEN 'low' THEN 3
                ELSE 4
            END,
            created_at DESC
            LIMIT 5
            """,
            (user_id,),
        )
        recent_alerts = [
            {
                "title": row.get("title"),
                "severity": row.get("severity"),
                "category": row.get("category"),
                "source": row.get("source"),
            }
            for row in (cursor.fetchall() or [])
        ]

        cursor.execute(
            """
            SELECT title, severity, category, source, created_at
            FROM alerts
            WHERE user_id = %s AND category = 'aqi'
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (user_id,),
        )
        aqi_row = cursor.fetchone()

        return {
            "total": int(counts.get("total", 0) or 0),
            "unread": int(counts.get("unread", 0) or 0),
            "high_severity": int(counts.get("high_severity", 0) or 0),
            "resolved": int(counts.get("resolved", 0) or 0),
            "top_categories": top_categories,
            "recent_alerts": recent_alerts,
            "latest_aqi": (
                {
                    "title": aqi_row.get("title"),
                    "severity": aqi_row.get("severity"),
                    "source": aqi_row.get("source"),
                }
                if aqi_row
                else None
            ),
        }
    finally:
        cursor.close()


def _context_signature(snapshot: dict[str, Any], alerts_ctx: dict[str, Any]) -> str:
    payload = json.dumps(
        {
            "version": TIPS_SIGNATURE_VERSION,
            "snapshot": snapshot,
            "alerts": alerts_ctx,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()


def _build_contextual_fallback_tips(snapshot: dict[str, Any], alerts_ctx: dict[str, Any], source: str, kg: float) -> list[dict[str, Any]]:
    biggest = str(snapshot.get("biggest_source") or source or "general").lower()
    transport = float(snapshot.get("transport_co2") or 0.0)
    electricity = float(snapshot.get("electricity_co2") or 0.0)
    food = float(snapshot.get("food_co2") or 0.0)
    total = float(snapshot.get("total_co2") or 0.0)
    risk_signal = _risk_signal(snapshot, alerts_ctx)

    if risk_signal == "AQI warning":
        return [
            {"tip": "Limit outdoor time until AQI improves, and keep windows closed during peak pollution hours.", "kg_saved_per_week": 0.8, "difficulty": "Easy"},
            {"tip": "Use indoor tasks or remote travel alternatives for the next few days.", "kg_saved_per_week": 1.5, "difficulty": "Easy"},
            {"tip": "Combine errands into one trip to reduce exposure and vehicle emissions.", "kg_saved_per_week": 2.1, "difficulty": "Medium"},
        ]

    if biggest == "transport" or transport >= max(electricity, food):
        return [
            {"tip": "Replace two short car trips with walking, cycling, or a shared ride this week.", "kg_saved_per_week": max(1.8, round(transport * 0.18, 1)), "difficulty": "Easy"},
            {"tip": "Batch your errands so you can cut one peak-hour trip entirely.", "kg_saved_per_week": max(2.2, round(transport * 0.22, 1)), "difficulty": "Medium"},
            {"tip": "If possible, choose bus or carpool for your longest recurring route.", "kg_saved_per_week": max(3.0, round(transport * 0.28, 1)), "difficulty": "Medium"},
        ]

    if biggest == "electricity" or electricity >= max(transport, food):
        return [
            {"tip": "Turn off standby loads and unplug chargers for the appliances you use least.", "kg_saved_per_week": max(1.2, round(electricity * 0.14, 1)), "difficulty": "Easy"},
            {"tip": "Cut AC or heater use by 30 minutes per day and raise or lower the setpoint by 1C.", "kg_saved_per_week": max(2.5, round(electricity * 0.2, 1)), "difficulty": "Medium"},
            {"tip": "Run high-power appliances in one efficient block instead of multiple short cycles.", "kg_saved_per_week": max(3.0, round(electricity * 0.24, 1)), "difficulty": "Medium"},
        ]

    if biggest == "food" or food >= max(transport, electricity):
        return [
            {"tip": "Swap one meat-heavy meal for a plant-based dinner today.", "kg_saved_per_week": max(1.5, round(food * 0.18, 1)), "difficulty": "Easy"},
            {"tip": "Use smaller portions of dairy and meat, and add more vegetables to the plate.", "kg_saved_per_week": max(2.0, round(food * 0.22, 1)), "difficulty": "Easy"},
            {"tip": "Plan two low-carbon meals before the week starts so you can repeat them easily.", "kg_saved_per_week": max(2.8, round(food * 0.26, 1)), "difficulty": "Medium"},
        ]

    if total <= 0:
        return FALLBACK_TIPS

    return [
        {"tip": "Keep logging transport, electricity, and food so EcoTrack can sharpen your recommendations.", "kg_saved_per_week": 0.9, "difficulty": "Easy"},
        {"tip": "Tackle the category with the highest share of your monthly footprint first.", "kg_saved_per_week": max(1.8, round(total * 0.16, 1)), "difficulty": "Easy"},
        {"tip": "Set one small weekly carbon target and review whether you hit it after a few days.", "kg_saved_per_week": max(2.2, round(total * 0.2, 1)), "difficulty": "Medium"},
    ]


def _risk_signal(snapshot: dict[str, Any], alerts_ctx: dict[str, Any]) -> str:
    top_categories = alerts_ctx.get("top_categories") or []
    latest_aqi = alerts_ctx.get("latest_aqi")
    recent_alerts = alerts_ctx.get("recent_alerts") or []

    if latest_aqi:
        severity = str(latest_aqi.get("severity") or "").lower()
        if severity == "high":
            return "AQI warning"
        if severity == "medium":
            return "AQI watch"
        return "Air quality"

    if top_categories:
        category = str(top_categories[0].get("category") or "").lower()
        if category == "transport":
            return "Transport spike"
        if category == "electricity":
            return "Electricity load"
        if category == "food":
            return "Food footprint"
        if category == "aqi":
            return "AQI signal"
        if category == "emission":
            return "Overall footprint"

    if recent_alerts:
        category = str(recent_alerts[0].get("category") or "").lower()
        if category == "transport":
            return "Transport focus"
        if category == "electricity":
            return "Electricity focus"
        if category == "food":
            return "Food focus"

    biggest = str(snapshot.get("biggest_source") or "general").lower()
    if biggest == "transport":
        return "Transport focus"
    if biggest == "electricity":
        return "Electricity focus"
    if biggest == "food":
        return "Food focus"
    return "General footprint"


def generate_tips_from_ai(source: str, kg: float, *, user_id: int | None = None) -> list[dict[str, Any]]:
    snapshot = _footprint_snapshot(user_id) if user_id is not None else None
    alerts_ctx = _alert_context(user_id) if user_id is not None else {}
    gemini_key = (current_app.config.get("GEMINI_API_KEY") or "").strip()
    model_name = (current_app.config.get("GEMINI_MODEL") or "gemini-1.5-flash").strip()

    if not gemini_key:
        return FALLBACK_TIPS

    try:
        client = genai.Client(api_key=gemini_key)
        system_prompt = (
            "You are an expert sustainability coach for EcoTrack AI. "
            "Return only valid JSON, no markdown, no bullet points, no extra explanation. "
            "Use the user's real footprint snapshot to produce 3 highly practical tips. "
            "Prioritize the biggest personal emission source and current alerts or AQI signals. "
            "Make the advice specific to transport, electricity, food, AQI, compliance, and day-to-day habits."
        )
        user_prompt = {
            "top_source": source,
            "top_source_kg": round(float(kg or 0), 2),
            "footprint_snapshot": snapshot,
            "alerts_context": alerts_ctx,
            "instructions": [
                "Return exactly 3 items.",
                "Each item must include tip, kg_saved_per_week, and difficulty.",
                "tip must be max 140 characters and tailored to this user's footprint.",
                "kg_saved_per_week must be a realistic weekly CO2 saving estimate.",
                "difficulty must be one of Easy, Medium, Hard.",
                "Prefer the categories with the highest monthly footprint or most urgent alerts first.",
                "If AQI alerts exist, suggest outdoor exposure reduction or indoor air quality steps.",
            ],
        }
        response = client.models.generate_content(
            model=model_name,
            contents=[system_prompt, json.dumps(user_prompt, ensure_ascii=False)],
            config=genai.types.GenerateContentConfig(
                temperature=0.7,
                top_p=0.9,
                max_output_tokens=600,
            ),
        )
        content = (getattr(response, "text", None) or "").strip()
        tips = _extract_json_array(content)
        return _normalize_tips(tips)
    except Exception:
        if snapshot is None:
            return FALLBACK_TIPS
        return _build_contextual_fallback_tips(snapshot, alerts_ctx, source, kg)


def get_or_generate_tips(user_id: int) -> dict:
    snapshot = _footprint_snapshot(user_id)
    alerts_ctx = _alert_context(user_id)
    signature = _context_signature(snapshot, alerts_ctx)
    cursor = _create_cursor()
    try:
        cursor.execute(
            """
            SELECT top_source, tips_json, generated_at, context_signature
            FROM eco_tips_cache
            WHERE user_id = %s AND generated_at >= DATE_SUB(NOW(), INTERVAL 6 HOUR)
            ORDER BY generated_at DESC
            LIMIT 1
            """,
            (user_id,),
        )
        row = cursor.fetchone()
    finally:
        cursor.close()

    if row:
        try:
            tips = json.loads(row.get("tips_json") or "[]")
            tips = _normalize_tips(tips)
            if (row.get("context_signature") or "") == signature:
                return {
                    "tips": tips,
                    "source": row.get("top_source") or "general",
                    "risk_signal": _risk_signal(snapshot, alerts_ctx),
                    "cached": True,
                }
        except Exception:
            pass

    source_info = get_top_emission_source(user_id)
    source = source_info.get("source", "general")
    tips = generate_tips_from_ai(source, float(source_info.get("kg", 0) or 0), user_id=user_id)

    cursor = _create_cursor()
    try:
        cursor.execute("DELETE FROM eco_tips_cache WHERE user_id = %s", (user_id,))
        cursor.execute(
            """
            INSERT INTO eco_tips_cache (user_id, top_source, context_signature, tips_json, generated_at)
            VALUES (%s, %s, %s, %s, NOW())
            """,
            (user_id, source, signature, json.dumps(tips)),
        )
        _commit()
    finally:
        cursor.close()

    return {"tips": tips, "source": source, "risk_signal": _risk_signal(snapshot, alerts_ctx), "cached": False}


def invalidate_tips_cache(user_id: int) -> None:
    cursor = _create_cursor()
    try:
        cursor.execute("DELETE FROM eco_tips_cache WHERE user_id = %s", (user_id,))
        _commit()
    finally:
        cursor.close()
