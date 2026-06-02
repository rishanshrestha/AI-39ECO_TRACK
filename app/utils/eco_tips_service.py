"""Service for generating and caching AI eco tips."""
from __future__ import annotations

import json
from typing import Any

from flask import current_app
from openai import OpenAI

from app.extensions import mysql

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
        tip_text = str(tip.get("tip", "")).strip()[:120]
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


def generate_tips_from_ai(source: str, kg: float) -> list[dict[str, Any]]:
    try:
        api_key = current_app.config.get("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("Missing OPENAI_API_KEY")
        client = OpenAI(api_key=api_key)
        system_prompt = (
            "You are an expert sustainability coach. Return ONLY a valid JSON array, "
            "no markdown, no explanation."
        )
        user_prompt = (
            "The user's top CO2 emission source is {source} at {kg:.1f} kg this month. "
            "Generate exactly 3 personalised reduction tips as a JSON array. "
            "Each object must have these exact keys: "
            "- tip: string (max 120 chars, actionable, specific) "
            "- kg_saved_per_week: float (realistic weekly saving in kg CO2) "
            "- difficulty: string (exactly one of: Easy, Medium, Hard) "
            "Return only the JSON array, no other text."
        ).format(source=source, kg=kg)
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.7,
        )
        content = response.choices[0].message.content.strip()
        tips = json.loads(content)
        return _normalize_tips(tips)
    except Exception:
        return FALLBACK_TIPS


def get_or_generate_tips(user_id: int) -> dict:
    cursor = _create_cursor()
    try:
        cursor.execute(
            """
            SELECT top_source, tips_json, generated_at
            FROM eco_tips_cache
            WHERE user_id = %s AND generated_at >= DATE_SUB(NOW(), INTERVAL 24 HOUR)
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
            return {"tips": tips, "source": row.get("top_source") or "general", "cached": True}
        except Exception:
            pass

    source_info = get_top_emission_source(user_id)
    source = source_info.get("source", "general")
    tips = generate_tips_from_ai(source, float(source_info.get("kg", 0) or 0))

    cursor = _create_cursor()
    try:
        cursor.execute("DELETE FROM eco_tips_cache WHERE user_id = %s", (user_id,))
        cursor.execute(
            """
            INSERT INTO eco_tips_cache (user_id, top_source, tips_json, generated_at)
            VALUES (%s, %s, %s, NOW())
            """,
            (user_id, source, json.dumps(tips)),
        )
        _commit()
    finally:
        cursor.close()

    return {"tips": tips, "source": source, "cached": False}


def invalidate_tips_cache(user_id: int) -> None:
    cursor = _create_cursor()
    try:
        cursor.execute("DELETE FROM eco_tips_cache WHERE user_id = %s", (user_id,))
        _commit()
    finally:
        cursor.close()
