from __future__ import annotations

import json
import random
from datetime import datetime, timedelta
from datetime import date
from typing import Any

import requests
from flask import current_app, render_template
from flask_login import current_user

from app.controllers import alerts_controller
from app.extensions import mysql


def _coerce_float(value: Any, default: float = 0.0) -> float:
    try:
        if value in (None, "", "N/A"):
            return float(default)
        return float(value)
    except (TypeError, ValueError):
        return float(default)


SEVERITY_PALETTE = {
    "good": "#4FA98C",
    "moderate": "#D4A33C",
    "sensitive": "#C97A3D",
    "unhealthy": "#B5483F",
    "hazardous": "#7A3550",
}

AQI_SEVERITY_RULES = [
    {"upper": 50, "key": "good", "label": "Good", "chip_label": "Good", "pct_range": (0, 18)},
    {"upper": 100, "key": "moderate", "label": "Moderate", "chip_label": "Moderate", "pct_range": (18, 36)},
    {"upper": 150, "key": "sensitive", "label": "Unhealthy for sensitive groups", "chip_label": "Sensitive groups", "pct_range": (36, 58)},
    {"upper": 200, "key": "unhealthy", "label": "Unhealthy", "chip_label": "Unhealthy", "pct_range": (58, 82)},
    {"upper": 300, "key": "hazardous", "label": "Hazardous", "chip_label": "Hazardous", "pct_range": (82, 100)},
]

POLLUTANT_SEVERITY_RULES = {
    "pm25": [
        {"upper": 12, "key": "good", "label": "Good", "chip_label": "Good", "pct_range": (8, 18)},
        {"upper": 35.4, "key": "moderate", "label": "Moderate", "chip_label": "Moderate", "pct_range": (18, 34)},
        {"upper": 55.4, "key": "sensitive", "label": "Unhealthy for sensitive groups", "chip_label": "Sensitive groups", "pct_range": (34, 56)},
        {"upper": 150.4, "key": "unhealthy", "label": "Unhealthy", "chip_label": "Unhealthy", "pct_range": (56, 82)},
        {"upper": 9999, "key": "hazardous", "label": "Hazardous", "chip_label": "Hazardous", "pct_range": (82, 98)},
    ],
    "pm10": [
        {"upper": 54, "key": "good", "label": "Good", "chip_label": "Good", "pct_range": (8, 18)},
        {"upper": 154, "key": "moderate", "label": "Moderate", "chip_label": "Moderate", "pct_range": (18, 34)},
        {"upper": 254, "key": "sensitive", "label": "Unhealthy for sensitive groups", "chip_label": "Sensitive groups", "pct_range": (34, 56)},
        {"upper": 354, "key": "unhealthy", "label": "Unhealthy", "chip_label": "Unhealthy", "pct_range": (56, 82)},
        {"upper": 9999, "key": "hazardous", "label": "Hazardous", "chip_label": "Hazardous", "pct_range": (82, 98)},
    ],
    "o3": [
        {"upper": 54, "key": "good", "label": "Good", "chip_label": "Good", "pct_range": (8, 18)},
        {"upper": 70, "key": "moderate", "label": "Moderate", "chip_label": "Moderate", "pct_range": (18, 34)},
        {"upper": 85, "key": "sensitive", "label": "Unhealthy for sensitive groups", "chip_label": "Sensitive groups", "pct_range": (34, 56)},
        {"upper": 105, "key": "unhealthy", "label": "Unhealthy", "chip_label": "Unhealthy", "pct_range": (56, 82)},
        {"upper": 9999, "key": "hazardous", "label": "Hazardous", "chip_label": "Hazardous", "pct_range": (82, 98)},
    ],
    "no2": [
        {"upper": 53, "key": "good", "label": "Good", "chip_label": "Good", "pct_range": (8, 18)},
        {"upper": 100, "key": "moderate", "label": "Moderate", "chip_label": "Moderate", "pct_range": (18, 34)},
        {"upper": 360, "key": "sensitive", "label": "Unhealthy for sensitive groups", "chip_label": "Sensitive groups", "pct_range": (34, 56)},
        {"upper": 649, "key": "unhealthy", "label": "Unhealthy", "chip_label": "Unhealthy", "pct_range": (56, 82)},
        {"upper": 9999, "key": "hazardous", "label": "Hazardous", "chip_label": "Hazardous", "pct_range": (82, 98)},
    ],
}


# ─── AQI level helpers ───────────────────────────────────────────────────────

def _severity_from_rules(value: Any, rules: list[dict[str, Any]], scale_max: float | None = None) -> dict[str, Any]:
    numeric = _coerce_float(value, 0.0)
    previous_upper = 0.0

    for rule in rules:
        if numeric <= float(rule["upper"]):
            low_pct, high_pct = rule["pct_range"]
            span = max(float(rule["upper"]) - previous_upper, 0.0001)
            ratio = min(1.0, max(0.0, (numeric - previous_upper) / span))
            pct = round(low_pct + (high_pct - low_pct) * ratio, 1)
            return {
                "key": rule["key"],
                "label": rule["label"],
                "chip_label": rule["chip_label"],
                "color": SEVERITY_PALETTE[rule["key"]],
                "pct": pct,
                "value": round(numeric, 1),
            }
        previous_upper = float(rule["upper"])

    last = rules[-1]
    return {
        "key": last["key"],
        "label": last["label"],
        "chip_label": last["chip_label"],
        "color": SEVERITY_PALETTE[last["key"]],
        "pct": 100.0 if scale_max is None else round(min(100.0, max(0.0, (numeric / scale_max) * 100.0)), 1),
        "value": round(numeric, 1),
    }


def get_severity(value: Any, kind: str) -> dict[str, Any]:
    if kind == "aqi":
        return _severity_from_rules(value, AQI_SEVERITY_RULES, scale_max=300.0)
    rules = POLLUTANT_SEVERITY_RULES.get(kind)
    if not rules:
        return {
            "key": "good",
            "label": "Good",
            "chip_label": "Good",
            "color": SEVERITY_PALETTE["good"],
            "pct": 10.0,
            "value": round(_coerce_float(value, 0.0), 1),
        }
    scale_max = float(rules[-2]["upper"]) if len(rules) > 1 else float(rules[-1]["upper"])
    return _severity_from_rules(value, rules, scale_max=scale_max)


def get_aqi_level(aqi: int) -> dict:
    severity = get_severity(aqi, "aqi")
    return {
        "label": severity["label"],
        "color": severity["color"],
        "glow": severity["color"],
        "pct": severity["pct"],
        "chip_label": severity["chip_label"],
    }


def get_pollutant_level(pollutant: str, value: float) -> tuple[str, int]:
    severity = get_severity(value, pollutant)
    return severity["color"], int(round(severity["pct"]))


def _build_pollutant_valley(aqi_data: dict[str, Any]) -> dict[str, Any]:
    metric_specs = [
        ("pm25", "PM2.5", "μg/m³"),
        ("pm10", "PM10", "μg/m³"),
        ("o3", "O3", "ppb"),
        ("no2", "NO2", "ppb"),
    ]
    width = 720
    height = 220
    baseline = 160
    amplitude = 108
    start_x = 90
    step = 180
    points: list[dict[str, Any]] = []

    for index, (key, name, unit) in enumerate(metric_specs):
        severity = get_severity(aqi_data.get(key, 0), key)
        x = start_x + (index * step)
        y = round(baseline - ((severity["pct"] / 100.0) * amplitude), 1)
        points.append(
            {
                "key": key,
                "name": name,
                "unit": unit,
                "value": severity["value"],
                "display_value": f"{severity['value']:.1f}".rstrip("0").rstrip("."),
                "color": severity["color"],
                "label": severity["label"],
                "chip_label": severity["chip_label"],
                "x": x,
                "y": y,
                "value_x": x,
                "value_y": max(28, y - 16),
                "label_x": x,
                "label_y": baseline + 26,
                "severity_pct": severity["pct"],
            }
        )

    return {
        "width": width,
        "height": height,
        "baseline": baseline,
        "polyline_points": " ".join(f"{point['x']},{point['y']}" for point in points),
        "points": points,
    }


def _build_aqi_dashboard_view(aqi_data: dict[str, Any]) -> dict[str, Any]:
    aqi_severity = get_severity(aqi_data.get("aqi", 0), "aqi")
    aqi_value = _coerce_float(aqi_data.get("aqi", 0), 0.0)
    aqi_meter_pct = round(min(100.0, max(0.0, (aqi_value / 300.0) * 100.0)), 1)
    meter_width = 1000
    meter_left = 60
    meter_right = 940
    meter_x = round(meter_left + ((aqi_meter_pct / 100.0) * (meter_right - meter_left)), 1)
    pollutant_valley = _build_pollutant_valley(aqi_data)

    return {
        "location": "Kathmandu, Nepal",
        "live_badge": "Live - updates every min",
        "aqi": {
            "value": int(round(aqi_value)),
            "severity_key": aqi_severity["key"],
            "severity_label": aqi_severity["label"],
            "severity_chip": aqi_severity["chip_label"],
            "severity_color": aqi_severity["color"],
            "marker_pct": aqi_meter_pct,
            "marker_x": meter_x,
        },
        "weather": {
            "temperature": round(_coerce_float(aqi_data.get("temp"), 0.0)),
            "temperature_display": f"{round(_coerce_float(aqi_data.get('temp'), 0.0))}",
            "temperature_raw": _coerce_float(aqi_data.get("temp"), 0.0),
            "note": str(aqi_data.get("weather_note") or "Local station estimate"),
            "city": str(aqi_data.get("weather_city") or aqi_data.get("city") or "Kathmandu, Nepal"),
            "humidity": _coerce_float(aqi_data.get("humidity"), 0.0),
            "wind": _coerce_float(aqi_data.get("wind"), 0.0),
            "rain": _coerce_float(aqi_data.get("rain"), 0.0),
            "updated": str(aqi_data.get("weather_updated") or aqi_data.get("updated") or "N/A"),
            "source": str(aqi_data.get("weather_source") or "AQI station data"),
        },
        "pollutants": pollutant_valley["points"],
        "valley": pollutant_valley,
        "advisory": [
            {
                "icon": "mask",
                "title": "Wear a mask",
                "subtitle": "Use an FFP2 or surgical mask outdoors.",
            },
            {
                "icon": "walk",
                "title": "Limit exposure",
                "subtitle": "Keep outdoor time short during peak hours.",
            },
            {
                "icon": "home",
                "title": "Seal indoor air",
                "subtitle": "Keep windows closed when traffic peaks.",
            },
            {
                "icon": "wind",
                "title": "Use air filtration",
                "subtitle": "Run a HEPA purifier if one is available.",
            },
        ],
    }


# ─── MySQL aqi_cache helpers ─────────────────────────────────────────────────

def _ensure_cache_table() -> None:
    cur = mysql.connection.cursor()
    try:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS aqi_cache (
                id         INT AUTO_INCREMENT PRIMARY KEY,
                city       VARCHAR(100) NOT NULL DEFAULT 'kathmandu',
                data       JSON         NOT NULL,
                fetched_at TIMESTAMP    DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        mysql.connection.commit()
    except Exception:
        pass
    finally:
        cur.close()


def _read_cache(city: str) -> dict | None:
    cur = mysql.connection.cursor()
    try:
        cur.execute(
            "SELECT data, fetched_at FROM aqi_cache WHERE city = %s ORDER BY fetched_at DESC LIMIT 1",
            (city,),
        )
        row = cur.fetchone()
    except Exception:
        return None
    finally:
        cur.close()
    if not row:
        return None
    if datetime.utcnow() - row["fetched_at"] >= timedelta(minutes=10):
        return None
    data_val = row["data"]
    return data_val if isinstance(data_val, dict) else json.loads(data_val)


def _write_cache(city: str, data: dict) -> None:
    cur = mysql.connection.cursor()
    try:
        cur.execute("DELETE FROM aqi_cache WHERE city = %s", (city,))
        cur.execute(
            "INSERT INTO aqi_cache (city, data, fetched_at) VALUES (%s, %s, NOW())",
            (city, json.dumps(data)),
        )
        mysql.connection.commit()
    except Exception:
        pass
    finally:
        cur.close()


# ─── Fallback mock data ───────────────────────────────────────────────────────

def _build_live_history(base_aqi: int) -> list[dict]:
    today = date.today()
    history = []
    for i in range(13, -1, -1):
        day = today - timedelta(days=i)
        variation = random.randint(-15, 15)
        history.append({
            "date": day.strftime("%b %d"),
            "aqi": max(10, base_aqi + variation),
        })
    return history


def _weather_query_city(raw_city: str) -> str:
    cleaned = (raw_city or "kathmandu").strip()
    if "(" in cleaned:
        cleaned = cleaned.split("(", 1)[0].strip()
    return cleaned.split(",", 1)[0].strip() or "kathmandu"


def _refresh_weather_snapshot(aqi_data: dict) -> dict:
    api_key = (
        current_app.config.get("WEATHER_API_KEY")
        or current_app.config.get("OWM_API_KEY")
        or current_app.config.get("OPENWEATHER_API_KEY")
        or ""
    )
    city_query = _weather_query_city(str(aqi_data.get("city", "kathmandu")))

    # Default metadata shown when weather API is unavailable.
    aqi_data.setdefault("weather_city", aqi_data.get("city", "Kathmandu, Nepal"))
    aqi_data.setdefault("weather_updated", aqi_data.get("updated", "N/A"))
    aqi_data.setdefault("weather_source", "AQI station data")
    aqi_data.setdefault("weather_note", "Local station estimate")

    if not api_key:
        return aqi_data

    try:
        weather_resp = requests.get(
            "https://api.openweathermap.org/data/2.5/weather",
            params={
                "q": city_query,
                "appid": api_key,
                "units": "metric",
            },
            timeout=6,
        )
        weather_resp.raise_for_status()
        payload = weather_resp.json()

        temp = payload.get("main", {}).get("temp")
        humidity = payload.get("main", {}).get("humidity")
        wind_ms = payload.get("wind", {}).get("speed")
        rain_1h = payload.get("rain", {}).get("1h", 0)
        weather_desc = payload.get("weather", [{}])[0].get("description", "Live weather")
        city_name = payload.get("name") or city_query
        country = payload.get("sys", {}).get("country")
        updated_epoch = payload.get("dt")

        if isinstance(temp, (int, float)):
            aqi_data["temp"] = round(temp)
        if isinstance(humidity, (int, float)):
            aqi_data["humidity"] = int(humidity)
        if isinstance(wind_ms, (int, float)):
            aqi_data["wind"] = round(wind_ms * 3.6, 1)
        if isinstance(rain_1h, (int, float)):
            aqi_data["rain"] = round(rain_1h, 1)

        if updated_epoch:
            updated_dt = datetime.utcfromtimestamp(updated_epoch)
            aqi_data["weather_updated"] = updated_dt.strftime("%b %d, %Y %H:%M UTC")
        aqi_data["weather_city"] = f"{city_name}, {country}" if country else city_name
        aqi_data["weather_source"] = "OpenWeather"
        aqi_data["weather_note"] = weather_desc.title()
        aqi_data["weather_live"] = True
    except Exception as exc:
        print(f"[AQI] weather refresh failed: {exc}")

    return aqi_data


def build_aqi_page_context() -> dict[str, Any]:
    token = current_app.config.get("WAQI_TOKEN", "")
    city  = current_app.config.get("WAQI_CITY", "@7096")

    _ensure_cache_table()

    aqi_data: dict | None = None

    # 1. Try WAQI first so the page shows the freshest live reading available.
    if token:
        try:
            resp = requests.get(
                f"https://api.waqi.info/feed/{city}/?token={token}",
                timeout=8,
            )
            raw = resp.json()
            if raw.get("status") != "ok":
                raise ValueError(f"WAQI status: {raw.get('status')}")
            d = raw["data"]
            base_aqi = int(d["aqi"])
            history = _build_live_history(base_aqi)
            aqi_data = {
                "aqi":      base_aqi,
                "pm25":     d["iaqi"].get("pm25", {}).get("v", "N/A"),
                "pm10":     d["iaqi"].get("pm10", {}).get("v", "N/A"),
                "o3":       d["iaqi"].get("o3",   {}).get("v", "N/A"),
                "no2":      d["iaqi"].get("no2",  {}).get("v", "N/A"),
                "temp":     d["iaqi"].get("t",    {}).get("v", "N/A"),
                "humidity": d["iaqi"].get("h",    {}).get("v", "N/A"),
                "wind":     d["iaqi"].get("w",    {}).get("v", "N/A"),
                "rain":     d["iaqi"].get("r",    {}).get("v", 0),
                "city":     d["city"]["name"],
                "updated":  d["time"]["s"],
                "source":   "live",
                "history":  history,
            }
            _write_cache(city, aqi_data)
        except Exception as exc:
            print(f"[AQI] fetch failed: {exc}")

    # 2. Fall back to the most recent cache if the live fetch failed.
    if not aqi_data:
        aqi_data = _read_cache(city)
        if aqi_data and aqi_data.get("source") == "live":
            aqi_data["history"] = _build_live_history(int(aqi_data.get("aqi", 0)))

    # 3. Fallback mock data when neither live data nor cache is available.
    if not aqi_data:
        today = date.today()
        fallback_history = [
            {
                "date": (today - timedelta(days=i)).strftime("%b %d"),
                "aqi": [98, 102, 108, 104, 110, 125, 132, 128, 120, 118, 115, 121, 118, 105][13 - i],
            }
            for i in range(13, -1, -1)
        ]

        aqi_data = {
            "aqi":      105,
            "pm25":     48,
            "pm10":     87.4,
            "o3":       44,
            "no2":      22,
            "temp":     19,
            "humidity": 63,
            "wind":     1.9,
            "rain":     8,
            "city":     "Kathmandu (estimated)",
            "updated":  date.today().strftime("%b %d, %Y"),
            "source":   "fallback",
            "history":  fallback_history,
            "weather_live": False,
        }

    # 4. Enrich with level + per-pollutant colours
    aqi_data = _refresh_weather_snapshot(aqi_data)

    aqi_data["level"] = get_aqi_level(int(aqi_data.get("aqi", 0)))
    for key in ("pm25", "pm10", "o3", "no2"):
        val = aqi_data.get(key, 0)
        if isinstance(val, (int, float)):
            color, pct = get_pollutant_level(key, val)
        else:
            color, pct = "#4a6a7a", 0
        aqi_data[f"{key}_color"] = color
        aqi_data[f"{key}_pct"]   = pct

    if getattr(current_user, "is_authenticated", False):
        try:
            alerts_controller.check_and_generate_alerts(int(current_user.id), aqi_data=aqi_data)
        except Exception:
            pass

    return {
        "aqi": aqi_data,
        "aqi_view": _build_aqi_dashboard_view(aqi_data),
    }


# ─── Route handlers ───────────────────────────────────────────────────────────

def aqi() -> str:
    """Alias kept for the bare /environment/ route."""
    return aqi_live()


def aqi_live() -> str:
    context = build_aqi_page_context()
    return render_template("environment/aqi.html", **context)
