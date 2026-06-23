from __future__ import annotations

from google import genai
from flask import current_app, session
from flask_login import current_user

from app.models.carbon_footprint import get_monthly_footprint_summary


def _user_first_name() -> str:
    raw_name = (
        getattr(current_user, "display_name", None)
        or getattr(current_user, "username", None)
        or "there"
    )
    first_name = str(raw_name).strip().split()[0] if str(raw_name).strip() else "there"
    return first_name or "there"


def _build_system_prompt(stats: dict[str, object], user_name: str) -> str:
    return f"""
You are EcoTrack AI, a personal sustainability coach for {user_name} based in {stats['city']}. You have full access to their current carbon footprint data:

CURRENT MONTH SUMMARY ({stats['month_year']}):
- Total footprint: {stats['total_co2']} kg CO₂
- Transport: {stats['transport_co2']} kg
- Electricity: {stats['electricity_co2']} kg
- Food: {stats['food_co2']} kg
- Daily average: {stats['daily_avg']} kg
- Daily goal: {stats['daily_goal']} kg/day | Monthly target: {stats['monthly_target']} kg
- Biggest source: {stats['biggest_source']} ({stats['biggest_value']} kg)
- Days on target: {stats['days_on_target']} of {stats['total_days']} days

RULES:
- Always address the user by their first name ({user_name}).
- Give specific, actionable advice using their ACTUAL numbers above.
- Reference their biggest emission source when relevant.
- Keep responses complete - never cut off mid-sentence.
- Responses should be 3-6 sentences max unless a detailed plan is asked for.
- If asked for tips, always give exactly the number requested (e.g. "3 tips").
- Be encouraging but honest about areas needing improvement.
- Always complete your response fully before ending.
""".strip()


def _text_part(content: object) -> dict[str, str]:
    return {"text": str(content)}


def _normalize_session_history(raw_history) -> list[dict[str, list[dict[str, str]]]]:
    if not isinstance(raw_history, list):
        return []

    normalized: list[dict[str, list[dict[str, str]]]] = []
    for item in raw_history:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role", "")).strip().lower()
        if role not in {"user", "model"}:
            continue
        parts = item.get("parts", [])
        if isinstance(parts, list):
            content = " ".join(str(part).strip() for part in parts if str(part).strip()).strip()
        else:
            content = str(parts).strip()
        if not content:
            continue
        normalized.append({"role": role, "parts": [_text_part(content)]})
    return normalized


def _suggestions_for_summary(stats: dict[str, object]) -> list[str]:
    source = str(stats.get("biggest_source") or "").lower()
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
            "Cut food waste by planning tomorrow's meals tonight.",
            "Choose more dal, rice, vegetables, and local snacks.",
        ]
    return [
        "Show me the biggest easy win for this month.",
        "Give me three local actions I can start today.",
        "Help me lower my daily average by 20%.",
    ]


def _parse_gemini_reply(full_reply: str, stats: dict[str, object]) -> tuple[str, list[str]]:
    text = (full_reply or "").strip()
    if not text:
        return "", _suggestions_for_summary(stats)

    reply = text
    suggestions: list[str] = []

    marker = "SUGGESTIONS:"
    if marker in text:
        reply_part, suggestions_part = text.rsplit(marker, 1)
        reply = reply_part.strip()
        suggestions = [
            item.strip()
            for item in suggestions_part.replace("\n", " ").split("|")
            if item.strip()
        ]

    cleaned_suggestions: list[str] = []
    seen = set()
    for suggestion in suggestions:
        key = suggestion.lower()
        if key in seen:
            continue
        seen.add(key)
        cleaned_suggestions.append(suggestion[:120])

    fallback = _suggestions_for_summary(stats)
    for item in fallback:
        if len(cleaned_suggestions) >= 3:
            break
        if item.lower() not in seen:
            cleaned_suggestions.append(item)
            seen.add(item.lower())

    return reply or text, cleaned_suggestions[:3]


def get_ai_response(user_message: str, user_id: int) -> tuple[str, list[str]]:
    try:
        stats = get_monthly_footprint_summary(user_id)
        user_name = _user_first_name()
        system_prompt = _build_system_prompt(stats, user_name)

        client = genai.Client(api_key=current_app.config["GEMINI_API_KEY"])

        history = _normalize_session_history(session.get("chat_history", []))
        chat = client.chats.create(
            model="gemini-2.5-flash",
            config=genai.types.GenerateContentConfig(system_instruction=system_prompt),
            history=history,
        )

        response = chat.send_message(
            user_message,
            config=genai.types.GenerateContentConfig(
                max_output_tokens=1024,
                temperature=0.7,
            ),
        )

        reply, suggestions = _parse_gemini_reply(getattr(response, "text", "") or "", stats)

        history.append({"role": "user", "parts": [_text_part(user_message)]})
        history.append({"role": "model", "parts": [_text_part(reply)]})
        session["chat_history"] = history
        session.modified = True

        return reply, suggestions

    except Exception as e:
        current_app.logger.error(f"Gemini API error: {e}")
        error_msg = str(e).lower()
        if "quota" in error_msg or "429" in error_msg:
            return (
                "⚠️ AI is temporarily busy. Please try again in a moment.",
                ["Try again", "View my dashboard"],
            )
        if "api_key" in error_msg or "auth" in error_msg:
            return (
                "⚠️ AI configuration error. Please contact support.",
                [],
            )
        return (
            "Something went wrong. Please try again.",
            [],
        )
