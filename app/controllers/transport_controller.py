from __future__ import annotations

import json
import math
from datetime import date

import requests
from flask import Blueprint, current_app, jsonify, render_template, request
from flask_login import current_user, login_required

from app.controllers import alerts_controller
from app.controllers.dashboard_controller import _fetch_sustainability_score
from app.models.transport_model import (
    get_co2_saved,
    insert_transport_log,
    get_recent_logs,
    get_today_co2,
    get_month_co2,
    get_total_trips,
)
from app.models.monthly_trends import refresh_monthly_summary
from app.utils.eco_tips_service import invalidate_tips_cache

transport_bp = Blueprint("transport", __name__, url_prefix="/footprint")
transport_api_bp = Blueprint("transport_api", __name__)

EMISSION_FACTORS = {
    "motorbike_petrol": 0.089,
    "motorbike_electric": 0.011,
    "car_petrol": 0.171,
    "car_diesel": 0.158,
    "car_electric": 0.042,
    "microbus": 0.028,
    "tempo": 0.032,
    "rickshaw_electric": 0.008,
    "walking": 0.000,
    "cycling": 0.000,
    "bicycle": 0.000,
    "flight_domestic": 0.255,
    "flight_international": 0.195,
    "bus": 0.089,
    "taxi": 0.171,
    "ebike": 0.022,
}

TRANSPORT_MODE_METADATA = {
    "motorbike_petrol": {"label": "Motorbike Petrol", "icon": "🏍️", "profile": "driving-car"},
    "motorbike_electric": {"label": "Motorbike Electric", "icon": "⚡", "profile": "driving-car"},
    "car_petrol": {"label": "Car Petrol", "icon": "🚗", "profile": "driving-car"},
    "car_diesel": {"label": "Car Diesel", "icon": "🚙", "profile": "driving-car"},
    "car_electric": {"label": "Car Electric", "icon": "🔋", "profile": "driving-car"},
    "microbus": {"label": "Microbus", "icon": "🚐", "profile": "driving-car"},
    "tempo": {"label": "Tempo", "icon": "🛺", "profile": "driving-car"},
    "rickshaw_electric": {"label": "Rickshaw Electric", "icon": "🛺", "profile": "foot-walking"},
    "walking": {"label": "Walking", "icon": "🚶", "profile": "foot-walking"},
    "cycling": {"label": "Cycling", "icon": "🚴", "profile": "cycling-regular"},
    "bicycle": {"label": "Bicycle", "icon": "🚲", "profile": "cycling-regular"},
    "flight_domestic": {"label": "Flight Domestic", "icon": "✈️", "profile": "flight"},
    "flight_international": {"label": "Flight International", "icon": "🌍", "profile": "flight"},
    "bus": {"label": "Bus", "icon": "🚌", "profile": "driving-car"},
    "taxi": {"label": "Taxi", "icon": "🚕", "profile": "driving-car"},
    "ebike": {"label": "E-Bike", "icon": "⚡", "profile": "cycling-regular"},
}

ALLOWED_PROFILES = {"driving-car", "cycling-regular", "foot-walking"}

FALLBACK_SPEED_KMPH = {
    "driving-car": 32.0,
    "cycling-regular": 14.0,
    "foot-walking": 5.0,
}

LOCAL_NEPAL_PLACES: list[tuple[str, float, float, str]] = [
    ("Koteshwor", 27.6781, 85.3498, "Kathmandu"),
    ("Thamel", 27.7154, 85.3123, "Kathmandu"),
    ("Baneshwor", 27.6925, 85.3350, "Kathmandu"),
    ("New Baneshwor", 27.6887, 85.3357, "Kathmandu"),
    ("Kalanki", 27.6936, 85.2810, "Kathmandu"),
    ("Lalitpur", 27.6644, 85.3188, "Lalitpur"),
    ("Bhaktapur", 27.6710, 85.4298, "Bhaktapur"),
    ("Ratna Park", 27.7049, 85.3145, "Kathmandu"),
    ("Tribhuvan International Airport", 27.6966, 85.3591, "Kathmandu"),
]


def _get_ors_key() -> str:
    return (current_app.config.get("ORS_API_KEY") or "").strip()


def _api_error(message: str, status: int):
    return jsonify({"error": message}), status


def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return the great-circle distance in km between two points."""
    radius_km = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = math.sin(d_phi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    return 2.0 * radius_km * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def _profile_for_mode(mode: str | None) -> str | None:
    if not mode:
        return None
    meta = TRANSPORT_MODE_METADATA.get(mode)
    return meta["profile"] if meta else None


def _distance_minutes_from_ors(payload: dict) -> tuple[float | None, float | None, dict | None]:
    routes = payload.get("routes") or []
    if routes:
        route = routes[0] or {}
        summary = route.get("summary") or {}
        distance_m = summary.get("distance", route.get("distance"))
        duration_s = summary.get("duration", route.get("duration"))
        geometry = route.get("geometry")
        if distance_m is not None and duration_s is not None:
            return float(distance_m) / 1000.0, float(duration_s) / 60.0, _normalize_geometry(geometry)

    features = payload.get("features") or []
    if not features:
        return None, None, None
    feature = features[0] or {}
    properties = feature.get("properties") or {}
    summary = properties.get("summary") or {}
    distance_m = summary.get("distance")
    duration_s = summary.get("duration")
    if distance_m is None or duration_s is None:
        segments = properties.get("segments") or []
        if segments:
            first_segment = segments[0] or {}
            distance_m = distance_m if distance_m is not None else first_segment.get("distance")
            duration_s = duration_s if duration_s is not None else first_segment.get("duration")
    geometry = feature.get("geometry")
    if distance_m is None or duration_s is None:
        return None, None, geometry
    return float(distance_m) / 1000.0, float(duration_s) / 60.0, geometry


def _decode_polyline(encoded: str, precision: int = 5) -> dict | None:
    if not encoded:
        return None

    coordinates: list[list[float]] = []
    index = 0
    lat = 0
    lon = 0
    factor = 10**precision

    while index < len(encoded):
        shift = 0
        result = 0
        while True:
            if index >= len(encoded):
                return None
            b = ord(encoded[index]) - 63
            index += 1
            result |= (b & 0x1F) << shift
            shift += 5
            if b < 0x20:
                break
        delta_lat = ~(result >> 1) if result & 1 else (result >> 1)
        lat += delta_lat

        shift = 0
        result = 0
        while True:
            if index >= len(encoded):
                return None
            b = ord(encoded[index]) - 63
            index += 1
            result |= (b & 0x1F) << shift
            shift += 5
            if b < 0x20:
                break
        delta_lon = ~(result >> 1) if result & 1 else (result >> 1)
        lon += delta_lon
        coordinates.append([lon / factor, lat / factor])

    return {"type": "LineString", "coordinates": coordinates}


def _normalize_geometry(geometry):
    if isinstance(geometry, dict):
        return geometry
    if isinstance(geometry, str):
        return _decode_polyline(geometry)
    return geometry


def _fallback_route(origin_lat: float, origin_lon: float, destination_lat: float, destination_lon: float, profile: str):
    distance_km = haversine(origin_lat, origin_lon, destination_lat, destination_lon)
    speed_kmh = FALLBACK_SPEED_KMPH.get(profile, 30.0)
    duration_min = (distance_km / speed_kmh) * 60.0 if distance_km > 0 else 0.0
    return {
        "distance_km": round(distance_km, 3),
        "duration_min": round(duration_min, 1),
        "geometry": {
            "type": "LineString",
            "coordinates": [
                [origin_lon, origin_lat],
                [destination_lon, destination_lat],
            ],
        },
        "route_source": "fallback",
    }


def _handle_ors_response(response: requests.Response, missing_route_message: str):
    if response.status_code in (401, 403):
        return _api_error("Invalid or missing ORS API key", 403)
    if response.status_code == 404:
        return _api_error(missing_route_message, 404)
    if response.status_code == 429:
        return _api_error("ORS rate limit exceeded, try again later", 429)
    if response.status_code >= 400:
        return _api_error(missing_route_message, response.status_code)
    return None


@transport_bp.route("/transport")
@login_required
def transport():
    uid = current_user.id
    try:
        logs = get_recent_logs(uid, 20)
    except Exception:
        current_app.logger.exception("Failed to load recent transport logs")
        logs = []

    try:
        today_co2 = get_today_co2(uid)
    except Exception:
        current_app.logger.exception("Failed to load today's transport CO2")
        today_co2 = 0

    try:
        month_co2 = get_month_co2(uid)
    except Exception:
        current_app.logger.exception("Failed to load monthly transport CO2")
        month_co2 = 0

    try:
        total_trips = get_total_trips(uid)
    except Exception:
        current_app.logger.exception("Failed to load total transport trips")
        total_trips = 0

    try:
        co2_saved = get_co2_saved(uid)
    except Exception:
        current_app.logger.exception("Failed to load CO2 savings")
        co2_saved = 0

    return render_template(
        "footprint/transport.html",
        logs=logs,
        today_co2=round(today_co2, 3),
        month_co2=round(month_co2, 3),
        total_trips=total_trips,
        co2_saved=round(co2_saved, 3),
        ors_enabled=bool(_get_ors_key()),
    )


@transport_bp.route("/api/log-transport", methods=["POST"])
@transport_bp.route("/transport/log", methods=["POST"])
@login_required
def log_transport():
    body = request.get_json(silent=True) or request.form or {}
    transport_mode = (body.get("transport_mode") or body.get("mode") or "").strip()
    distance_km = body.get("distance_km", 0)
    co2_kg = body.get("co2_kg", 0)
    origin_name = (body.get("origin_name") or body.get("origin") or "").strip()
    destination_name = (body.get("destination_name") or body.get("destination") or "").strip()
    route_label = (body.get("route_label") or "").strip()

    if not transport_mode:
        return jsonify({"success": False, "error": "Transport mode is required."}), 400
    try:
        distance_value = float(distance_km)
        co2_value = float(co2_kg)
    except (TypeError, ValueError):
        return jsonify({"success": False, "error": "Invalid distance or CO2 value."}), 400
    if distance_value <= 0:
        return jsonify({"error": "Missing required fields"}), 400

    if not route_label:
        if origin_name and destination_name:
            route_label = f"{origin_name} → {destination_name}"
        elif origin_name:
            route_label = origin_name
        else:
            route_label = "Transport trip"

    route_parts = route_label.split(" \u2192 ")
    origin = route_parts[0].strip() if len(route_parts) >= 2 else route_label
    destination = route_parts[1].strip() if len(route_parts) >= 2 else ""
    try:
        log_id = insert_transport_log(
            current_user.id,
            transport_mode,
            distance_value,
            co2_value,
            route_label,
            origin,
            destination,
        )
    except Exception:
        current_app.logger.exception("Failed to persist transport log")
        return jsonify({"error": "Unable to save transport activity"}), 500

    try:
        alerts_controller.check_and_generate_alerts(current_user.id)
    except Exception:
        current_app.logger.exception("Failed to refresh alerts after transport log")

    try:
        invalidate_tips_cache(current_user.id)
    except Exception:
        current_app.logger.exception("Failed to invalidate eco tips after transport log")

<<<<<<< HEAD
    sustainability_score = _fetch_sustainability_score(int(current_user.id))
=======
    try:
        today = date.today()
        refresh_monthly_summary(current_user.id, today.year, today.month)
    except Exception:
        current_app.logger.exception("Failed to refresh monthly summary after transport log")

>>>>>>> e07b671332623b680d8af1eac95bab3e3af04c4b
    return jsonify(
        {
            "success": True,
            "persisted": True,
            "message": "Activity saved to database",
            "log_id": log_id,
            "sustainability_score": sustainability_score,
            "entry": {
                "transport_mode": transport_mode,
                "distance_km": distance_value,
                "co2_kg": co2_value,
                "route_label": route_label,
            },
        }
    )


@transport_api_bp.get("/api/geocode")
@login_required
def api_geocode():
    query = (request.args.get("q") or "").strip()
    if not query:
        return _api_error("Query parameter q is required", 400)

    ors_key = _get_ors_key()
    if not ors_key:
        return _api_error("ORS_API_KEY missing from .env", 500)

    try:
        response = requests.get(
            "https://api.openrouteservice.org/geocode/search",
            params={
                "api_key": ors_key,
                "text": query,
                "boundary.country": "NP",
                "size": 5,
            },
            headers={"Authorization": ors_key, "Accept": "application/json"},
            timeout=10,
        )
    except requests.Timeout:
        return _api_error("ORS request timed out", 504)
    except requests.RequestException:
        return _api_error("Network error while contacting ORS", 502)

    if response.status_code in (401, 403):
        return _api_error("Invalid or missing ORS API key", 403)
    if response.status_code == 429:
        return _api_error("ORS rate limit exceeded, try again later", 429)
    if response.status_code >= 400:
        return _api_error("Unable to geocode location", response.status_code)

    try:
        payload = response.json()
    except ValueError:
        return _api_error("Unable to geocode location", 502)

    results = []
    for feature in payload.get("features") or []:
        geometry = feature.get("geometry") or {}
        coordinates = geometry.get("coordinates") or []
        if len(coordinates) < 2:
            continue
        lon, lat = coordinates[:2]
        label = feature.get("properties", {}).get("label") or feature.get("properties", {}).get("name") or query
        results.append({"label": label, "lat": lat, "lon": lon})
    return jsonify(results)


@transport_api_bp.post("/api/route")
@login_required
def api_route():
    body = request.get_json(silent=True) or {}
    origin = body.get("origin")
    destination = body.get("destination")
    mode = (body.get("mode") or "").strip()
    profile = (body.get("profile") or _profile_for_mode(mode) or "").strip()

    if not isinstance(origin, list) or not isinstance(destination, list) or len(origin) < 2 or len(destination) < 2:
        return _api_error("Origin and destination are required", 400)

    try:
        origin_lat = float(origin[0])
        origin_lon = float(origin[1])
        destination_lat = float(destination[0])
        destination_lon = float(destination[1])
    except (TypeError, ValueError):
        return _api_error("Origin and destination must be numeric coordinate pairs", 400)

    if profile == "flight":
        distance_km = haversine(origin_lat, origin_lon, destination_lat, destination_lon)
        duration_min = distance_km / 800.0 * 60.0 if distance_km > 0 else 0.0
        return jsonify(
            {
                "distance_km": round(distance_km, 3),
                "duration_min": round(duration_min, 1),
                "geometry": None,
            }
        )

    if profile not in ALLOWED_PROFILES:
        return _api_error("Unsupported transport profile", 400)

    ors_key = _get_ors_key()
    if not ors_key:
        return _api_error("ORS_API_KEY missing from .env", 500)

    try:
        response = requests.post(
            f"https://api.openrouteservice.org/v2/directions/{profile}/json",
            headers={
                "Authorization": ors_key,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            json={"coordinates": [[origin_lon, origin_lat], [destination_lon, destination_lat]]},
            timeout=15,
        )
    except requests.Timeout:
        return _api_error("ORS request timed out", 504)
    except requests.RequestException:
        return _api_error("Network error while contacting ORS", 502)

    handled_error = _handle_ors_response(response, "Route not found between these locations")
    if handled_error:
        current_app.logger.warning(
            "ORS route lookup failed with status %s: %s",
            response.status_code,
            response.text[:500],
        )
        if response.status_code in (404, 406):
            return jsonify(_fallback_route(origin_lat, origin_lon, destination_lat, destination_lon, profile))
        return handled_error

    try:
        payload = response.json()
    except ValueError:
        current_app.logger.warning("ORS route response was not JSON: %s", response.text[:500])
        return jsonify(_fallback_route(origin_lat, origin_lon, destination_lat, destination_lon, profile))

    distance_km, duration_min, geometry = _distance_minutes_from_ors(payload)
    if distance_km is None or duration_min is None:
        current_app.logger.warning("ORS route response missing summary/segments: %s", payload)
        return jsonify(_fallback_route(origin_lat, origin_lon, destination_lat, destination_lon, profile))

    return jsonify(
        {
            "distance_km": round(distance_km, 3),
            "duration_min": round(duration_min, 1),
            "geometry": geometry,
        }
    )


@transport_api_bp.post("/api/co2")
@login_required
def api_co2():
    body = request.get_json(silent=True) or {}
    try:
        distance_km = float(body.get("distance_km", 0))
    except (TypeError, ValueError):
        return _api_error("distance_km is required", 400)

    mode = (body.get("mode") or "").strip()
    if mode not in EMISSION_FACTORS:
        return _api_error("Unsupported transport mode", 400)

    factor = EMISSION_FACTORS[mode]
    co2_kg = round(distance_km * factor, 3)
    return jsonify({"co2_kg": co2_kg, "mode": mode, "distance_km": round(distance_km, 3)})
