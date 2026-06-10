from __future__ import annotations

import json
from calendar import monthrange
from datetime import date, datetime, timedelta
from typing import Any

import google.generativeai as genai
from flask import Blueprint, current_app, jsonify, render_template, request, session
from flask_login import current_user, login_required

from app.controllers import chatbot_controller
from app.extensions import csrf, mysql

chatbot_bp = Blueprint("chatbot", __name__, url_prefix="/chatbot")
chat_api_bp = Blueprint("chat_api", __name__)


def _table_exists(cursor, table_name: str) -> bool:
    cursor.execute("SHOW TABLES LIKE %s", (table_name,))
    return cursor.fetchone() is not None


def _month_window(today: date) -> tuple[date, date, int]:
    days_in_month = monthrange(today.year, today.month)[1]
    first_day = today.replace(day=1)
    next_month = first_day + timedelta(days=days_in_month)
    return first_day, next_month, days_in_month


def _coerce_day(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return None


def _sum_query(cursor, query: str, params: tuple[Any, ...]) -> float:
    cursor.execute(query, params)
    row = cursor.fetchone() or {}
    return float(row.get("total") or 0.0)


def _month_stats(user_id: int) -> dict[str, Any]:
    today = date.today()
    month_start, next_month_start, days_in_month = _month_window(today)
    daily_goal = 10.0

    cursor = mysql.connection.cursor()
    try:
        has_transport_logs = _table_exists(cursor, "transport_logs")
        has_electricity_logs = _table_exists(cursor, "electricity_logs")
        has_user_activity = _table_exists(cursor, "user_activity")

        transport_kg = 0.0
        electricity_kg = 0.0
        food_kg = 0.0
        daily_totals: dict[date, float] = {}

        if has_transport_logs:
            transport_kg = _sum_query(
                cursor,
                """
                SELECT COALESCE(SUM(co2_kg), 0) AS total
                FROM transport_logs
                WHERE user_id = %s
                  AND trip_date >= %s
                  AND trip_date < %s
                """,
                (user_id, month_start, next_month_start),
            )
            cursor.execute(
                """
                SELECT trip_date AS day_key, COALESCE(SUM(co2_kg), 0) AS total
                FROM transport_logs
                WHERE user_id = %s
                  AND trip_date >= %s
                  AND trip_date <= %s
                GROUP BY trip_date
                """,
                (user_id, month_start, today),
            )
            for row in cursor.fetchall() or []:
                day_key = _coerce_day(row.get("day_key"))
                if day_key:
                    daily_totals[day_key] = daily_totals.get(day_key, 0.0) + float(row.get("total") or 0.0)

        if has_electricity_logs:
            electricity_kg = _sum_query(
                cursor,
                """
                SELECT COALESCE(SUM(co2_kg), 0) AS total
                FROM electricity_logs
                WHERE user_id = %s
                  AND DATE(logged_at) >= %s
                  AND DATE(logged_at) < %s
                """,
                (user_id, month_start, next_month_start),
            )
            cursor.execute(
                """
                SELECT DATE(logged_at) AS day_key, COALESCE(SUM(co2_kg), 0) AS total
                FROM electricity_logs
                WHERE user_id = %s
                  AND DATE(logged_at) >= %s
                  AND DATE(logged_at) <= %s
                GROUP BY DATE(logged_at)
                """,
                (user_id, month_start, today),
            )
            for row in cursor.fetchall() or []:
                day_key = _coerce_day(row.get("day_key"))
                if day_key:
                    daily_totals[day_key] = daily_totals.get(day_key, 0.0) + float(row.get("total") or 0.0)

        if has_user_activity:
            food_kg = _sum_query(
                cursor,
                """
                SELECT COALESCE(SUM(co2_kg), 0) AS total
                FROM user_activity
                WHERE user_id = %s
                  AND LOWER(category) = 'food'
                  AND COALESCE(activity_date, DATE(created_at)) >= %s
                  AND COALESCE(activity_date, DATE(created_at)) < %s
                """,
                (user_id, month_start, next_month_start),
            )
            cursor.execute(
                """
                SELECT COALESCE(activity_date, DATE(created_at)) AS day_key,
                       COALESCE(SUM(co2_kg), 0) AS total
                FROM user_activity
                WHERE user_id = %s
                  AND LOWER(category) = 'food'
                  AND COALESCE(activity_date, DATE(created_at)) >= %s
                  AND COALESCE(activity_date, DATE(created_at)) <= %s
                GROUP BY COALESCE(activity_date, DATE(created_at))
                """,
                (user_id, month_start, today),
            )
            for row in cursor.fetchall() or []:
                day_key = _coerce_day(row.get("day_key"))
                if day_key:
                    daily_totals[day_key] = daily_totals.get(day_key, 0.0) + float(row.get("total") or 0.0)

        total_kg = round(transport_kg + electricity_kg + food_kg, 2)
        daily_average = round(total_kg / max(1, today.day), 2)
        monthly_goal = round(daily_goal * days_in_month, 2)
        month_progress_pct = round((total_kg / monthly_goal) * 100, 1) if monthly_goal else 0.0

        sources = [
            ("Transport", round(transport_kg, 2), "#1D9E75"),
            ("Electricity", round(electricity_kg, 2), "#378ADD"),
            ("Food", round(food_kg, 2), "#EF9F27"),
        ]
        biggest_source_name, biggest_source_kg, biggest_source_color = max(sources, key=lambda item: item[1])

        days_on_target = 0
        for offset in range(today.day):
            day_key = month_start + timedelta(days=offset)
            if daily_totals.get(day_key, 0.0) <= daily_goal:
                days_on_target += 1

        return {
            "user_name": getattr(current_user, "display_name", None) or getattr(current_user, "username", "there"),
            "month_label": today.strftime("%B %Y"),
            "transport_kg": round(transport_kg, 2),
            "electricity_kg": round(electricity_kg, 2),
            "food_kg": round(food_kg, 2),
            "total_kg": total_kg,
            "daily_average": daily_average,
            "daily_goal": daily_goal,
            "monthly_goal": monthly_goal,
            "days_on_target": days_on_target,
            "days_in_month": days_in_month,
            "days_elapsed": today.day,
            "biggest_source_name": biggest_source_name,
            "biggest_source_kg": biggest_source_kg,
            "biggest_source_color": biggest_source_color,
            "month_progress_pct": month_progress_pct,
            "location": "Kathmandu, Nepal",
        }
    finally:
        cursor.close()


def _normalize_history(history: Any) -> list[dict[str, str]]:
    if not isinstance(history, list):
        return []

    normalized: list[dict[str, str]] = []
    for item in history[-10:]:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role", "")).strip().lower()
        content = str(item.get("content", "")).strip()
        if role not in {"user", "assistant"} or not content:
            continue
        normalized.append({"role": role, "content": content[:4000]})
    return normalized


def _fallback_suggestions(stats: dict[str, Any]) -> list[str]:
    source = str(stats.get("biggest_source_name") or "").lower()
    if source == "transport":
        return [
            "Try one bus or walk trip for a short commute.",
            "Combine errands into one ride this week.",
            "Compare taxi and bus options for the same route.",
        ]
    if source == "electricity":
        return [
            "Turn off unused lights and fans during the day.",
            "Set AC a little warmer and use a fan when possible.",
            "Unplug chargers and standby devices overnight.",
        ]
    if source == "food":
        return [
            "Swap one meat-heavy meal for a plant-based option.",
            "Cut food waste by planning tomorrow’s meals tonight.",
            "Choose more dal, rice, vegetables, and local snacks.",
        ]
    return [
        "Show me the biggest easy win for this month.",
        "Give me three local actions I can start today.",
        "Help me lower my daily average by 20%.",
    ]


def _parse_reply(content: str) -> tuple[str, list[str]]:
    text = (content or "").strip()
    if not text:
        return "", []

    lines = [line.rstrip() for line in text.splitlines()]
    suggestions_line = ""

    for line in reversed(lines):
        stripped = line.strip()
        if stripped.upper().startswith("SUGGESTIONS:"):
            suggestions_line = stripped.split(":", 1)[1].strip()
            break

    reply_lines = [line for line in lines if not line.strip().upper().startswith("SUGGESTIONS:")]
    reply = "\n".join(reply_lines).strip() or text

    suggestions: list[str] = []
    if suggestions_line:
        try:
            parsed = json.loads(suggestions_line)
            if isinstance(parsed, list):
                suggestions = [str(item).strip() for item in parsed if str(item).strip()]
        except Exception:
            suggestions = []

    deduped: list[str] = []
    seen = set()
    for suggestion in suggestions:
        key = suggestion.lower()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(suggestion[:120])

    return reply, deduped[:5]


def build_system_prompt(stats: dict[str, Any]) -> str:
    return (
        "You are EcoTrack AI, a warm and practical sustainability coach for a user in Kathmandu, Nepal. "
        "Answer with concise, useful advice that matches the user's current footprint data. "
        "Keep the tone supportive and non-judgmental. Do not mention that you are an AI model. "
        "Use the user's monthly footprint context exactly as given below.\n\n"
        f"User: {stats['user_name']}\n"
        f"Location: {stats['location']}\n"
        f"Month: {stats['month_label']}\n"
        f"Transport this month: {stats['transport_kg']:.2f} kg CO2\n"
        f"Electricity this month: {stats['electricity_kg']:.2f} kg CO2\n"
        f"Food this month: {stats['food_kg']:.2f} kg CO2\n"
        f"Total this month: {stats['total_kg']:.2f} kg CO2\n"
        f"Daily average this month: {stats['daily_average']:.2f} kg CO2/day\n"
        f"Daily goal: {stats['daily_goal']:.2f} kg CO2/day\n"
        f"Monthly goal: {stats['monthly_goal']:.2f} kg CO2/month\n"
        f"Biggest source: {stats['biggest_source_name']} ({stats['biggest_source_kg']:.2f} kg CO2)\n"
        f"Days on target: {stats['days_on_target']} of {stats['days_elapsed']} days so far\n"
        f"Days in month: {stats['days_in_month']}\n\n"
        "Answer the user's question directly. End your response with one final line that starts exactly with "
        "SUGGESTIONS: and list exactly three short, actionable suggestion chips separated by |. "
        "Do not use markdown tables. Avoid bullets unless they help the explanation. "
        "Keep the response under 250 words."
    )


def _call_openai(message, history, stats):
    try:
        genai.configure(api_key=current_app.config['GEMINI_API_KEY'])

        model = genai.GenerativeModel(
            model_name="gemini-2.5-flash",
            system_instruction=build_system_prompt(stats)
        )

        gemini_history = []
        for msg in history[-10:]:
            role = msg.get('role', '')
            content = str(msg.get('content', ''))
            if role == 'user':
                gemini_history.append({
                    "role": "user",
                    "parts": [content]
                })
            elif role == 'assistant':
                gemini_history.append({
                    "role": "model",
                    "parts": [content]
                })

        chat = model.start_chat(history=gemini_history)

        response = chat.send_message(
            message,
            generation_config=genai.types.GenerationConfig(
                max_output_tokens=400,
                temperature=0.7,
            )
        )

        full_reply = response.text

        if "SUGGESTIONS:" in full_reply:
            parts = full_reply.split("SUGGESTIONS:")
            reply = parts[0].strip()
            try:
                suggestions = json.loads(parts[1].strip())
                if not isinstance(suggestions, list):
                    suggestions = []
            except Exception:
                suggestions = []
        else:
            reply = full_reply.strip()
            suggestions = []

        return reply, suggestions

    except Exception as e:
        current_app.logger.error(f"Gemini API error: {e}")
        error_msg = str(e).lower()
        if "quota" in error_msg or "429" in error_msg:
            return (
                "⚠️ AI is temporarily busy. Please try again in a moment.",
                ["Try again", "View my dashboard"]
            )
        elif "api_key" in error_msg or "auth" in error_msg:
            return (
                "⚠️ AI configuration error. Please contact support.",
                []
            )
        else:
            return (
                "Something went wrong. Please try again.",
                []
            )


@chatbot_bp.get("")
@chatbot_bp.get("/")
@login_required
def index():
    stats = _month_stats(int(current_user.id))
    return render_template("chatbot.html", **stats)


@chat_api_bp.get("/api/chat/health")
def health():
    return jsonify(
        {
            "status": "ok",
            "api_key_configured": bool(current_app.config.get("GEMINI_API_KEY")),
        }
    )


@chat_api_bp.post("/api/chat")
@csrf.exempt
@login_required
def chat():
    payload = request.get_json(silent=True) or {}
    action = str(payload.get("action", "")).strip().lower()
    if action == "clear" or payload.get("clear_chat"):
        session.pop("chat_history", None)
        session.modified = True
        return jsonify({"reply": "", "suggestions": []}), 200

    message = str(payload.get("message", "")).strip()

    if not message:
        return jsonify({"reply": "", "suggestions": [], "error": "Message is required."}), 200

    if not session.get("chat_history") and isinstance(payload.get("history"), list):
        session["chat_history"] = [
            {"role": item["role"], "parts": [item["content"]]}
            for item in _normalize_history(payload.get("history"))
        ]
        session.modified = True

    try:
        reply, suggestions = chatbot_controller.get_ai_response(message, int(current_user.id))
        return jsonify({"reply": reply, "suggestions": suggestions}), 200
    except Exception as exc:
        current_app.logger.error(f"chatbot request failed\n{exc}")
        return jsonify(
            {
                "reply": "Something went wrong. Please try again.",
                "suggestions": []
            }
        ), 200
