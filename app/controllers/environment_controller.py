from __future__ import annotations

import json
import random
from datetime import datetime, timedelta
from datetime import date

import requests
from flask import current_app, render_template
from flask_login import current_user

from app.controllers import alerts_controller
from app.extensions import mysql


# ─── AQI level helpers ───────────────────────────────────────────────────────

def get_aqi_level(aqi: int) -> dict:
    if aqi <= 50:
        return {"label": "Good",                    "color": "#00c853", "glow": "#00c85322", "pct": 10}
    if aqi <= 100:
        return {"label": "Moderate",                "color": "#ffd600", "glow": "#ffd60022", "pct": 30}
    if aqi <= 150:
        return {"label": "Unhealthy for Sensitive", "color": "#ff9800", "glow": "#ff980022", "pct": 43}
    if aqi <= 200:
        return {"label": "Unhealthy",               "color": "#f44336", "glow": "#f4433622", "pct": 65}
    if aqi <= 300:
        return {"label": "Very Unhealthy",          "color": "#9c27b0", "glow": "#9c27b022", "pct": 82}
    return     {"label": "Hazardous",               "color": "#7b1fa2", "glow": "#7b1fa222", "pct": 95}


def get_pollutant_level(pollutant: str, value: float) -> tuple[str, int]:
    thresholds: dict[str, list[tuple]] = {
        "pm25": [(12, "#00c853", 15), (35, "#ffd600", 35), (55, "#ff9800", 55), (150, "#f44336", 75), (999, "#9c27b0", 95)],
        "pm10": [(54, "#00c853", 15), (154, "#ffd600", 40), (254, "#ff9800", 60), (354, "#f44336", 80), (999, "#9c27b0", 95)],
        "o3":   [(54, "#00c853", 20), (70,  "#ffd600", 40), (85,  "#ff9800", 55), (105, "#f44336", 75), (999, "#9c27b0", 95)],
        "no2":  [(53, "#00c853", 15), (100, "#ffd600", 35), (360, "#ff9800", 60), (649, "#f44336", 80), (999, "#9c27b0", 95)],
    }
    for thresh, color, pct in thresholds.get(pollutant, []):
        if value <= thresh:
            return color, pct
    return "#9c27b0", 95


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
    if datetime.utcnow() - row["fetched_at"] >= timedelta(hours=1):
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
    api_key = current_app.config.get("WEATHER_API_KEY", "")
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
    except Exception as exc:
        print(f"[AQI] weather refresh failed: {exc}")

    return aqi_data


# ─── Route handlers ───────────────────────────────────────────────────────────

def aqi() -> str:
    """Alias kept for the bare /environment/ route."""
    return aqi_live()


def aqi_live() -> str:
    token = current_app.config.get("WAQI_TOKEN", "")
    city  = current_app.config.get("WAQI_CITY", "@7096")

    _ensure_cache_table()

    # 1. Try 1-hour MySQL cache
    aqi_data: dict | None = _read_cache(city)
    if aqi_data and aqi_data.get("source") == "live":
        # Keep chart dates fresh even when serving from cache.
        aqi_data["history"] = _build_live_history(int(aqi_data.get("aqi", 0)))

    # 2. Live WAQI fetch
    if not aqi_data:
        try:
            resp = requests.get(
                f"https://api.waqi.info/feed/{city}/?token={token}",
                timeout=6,
            )
            print("WAQI status:", resp.status_code)
            print("WAQI response:", resp.text[:300])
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
            aqi_data = None

    # 3. Fallback mock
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

    return render_template("environment/aqi.html", aqi=aqi_data)
