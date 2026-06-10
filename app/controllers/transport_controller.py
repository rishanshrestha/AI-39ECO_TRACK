from flask import Blueprint, current_app, jsonify, render_template, request
from flask_login import current_user, login_required
import requests as http_requests
from datetime import date, datetime
from math import atan2, cos, radians, sin, sqrt

from app.controllers import alerts_controller
from app.models.transport_model import (
    get_active_transport_modes,
    get_transport_history,
    get_transport_stats,
    get_recent_logs,
    get_today_co2,
    get_month_co2,
    get_total_trips,
    get_co2_saved,
    insert_transport_log,
)

transport_bp = Blueprint("transport", __name__, url_prefix="/footprint")

EMISSION_FACTORS = {
    "Car": 0.171,
    "Bus": 0.089,
    "Train": 0.041,
    "Flight": 0.255,
    "Motorbike": 0.114,
    "Taxi": 0.171,
    "E-Bike": 0.012,
    "Bicycle": 0.0,
    "Walking": 0.0,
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


@transport_bp.route("/transport")
@login_required
def transport():
    uid = current_user.id
    logs = get_recent_logs(uid, 20)
    today_co2 = get_today_co2(uid)
    total_trips = get_total_trips(uid)
    month_co2 = get_month_co2(uid)
    co2_saved = get_co2_saved(uid)
    month_label = datetime.utcnow().strftime("%B %Y")
    transport_modes = []
    for mode in get_active_transport_modes():
        transport_modes.append(
            {
                "id": mode.get("id"),
                "name": mode.get("name"),
                "icon_class": mode.get("icon_class"),
                "fuel_type": mode.get("fuel_type"),
                "co2_per_km": float(mode.get("co2_per_km") or 0),
                "is_active": int(mode.get("is_active") or 0),
            }
        )
    return render_template(
        "footprint/transport.html",
        logs=logs,
        today_co2=round(today_co2, 3),
        total_trips=total_trips,
        month_co2=round(month_co2, 3),
        co2_saved=round(co2_saved, 3),
        ors_api_key=current_app.config.get("ORS_API_KEY", ""),
        recent_trips=get_transport_history(uid, limit=5),
        month_label=month_label,
        transport_modes=transport_modes,
    )


@transport_bp.route("/api/ors-key", methods=["GET"])
@login_required
def get_ors_key():
    ors_key = (current_app.config.get("ORS_API_KEY") or "").strip()
    if not ors_key:
        return jsonify({"error": "ORS_API_KEY is not configured"}), 400
    return jsonify({"api_key": ors_key})


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius_km = 6371.0
    d_lat = radians(lat2 - lat1)
    d_lon = radians(lon2 - lon1)
    a = sin(d_lat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(d_lon / 2) ** 2
    return radius_km * 2 * atan2(sqrt(a), sqrt(1 - a))


def _to_geojson_feature(lon: float, lat: float, label: str, region: str = "") -> dict:
    return {
        "geometry": {"coordinates": [lon, lat]},
        "properties": {
            "label": label,
            "name": label.split(",")[0].strip() if label else "Unknown",
            "region": region,
            "country": "Nepal",
        },
    }


def _local_place_features(text: str, limit: int = 6) -> list[dict]:
    q = text.strip().lower()
    if len(q) < 2:
        return []

    scored: list[tuple[int, dict]] = []
    for name, lat, lon, region in LOCAL_NEPAL_PLACES:
        n = name.lower()
        if n.startswith(q):
            score = 0
        elif q in n:
            score = 1
        else:
            continue
        scored.append((score, _to_geojson_feature(lon, lat, f"{name}, {region}, Nepal", region)))

    scored.sort(key=lambda x: x[0])
    return [item[1] for item in scored[:limit]]


def _geocode_with_nominatim(text: str) -> list[dict]:
    response = http_requests.get(
        "https://nominatim.openstreetmap.org/search",
        params={
            "q": text,
            "countrycodes": "np",
            "format": "jsonv2",
            "limit": 6,
            "addressdetails": 1,
        },
        headers={
            "Accept": "application/json",
            "User-Agent": "EcoTrackAI/1.0 (transport geocoder)",
        },
        timeout=3,
    )
    if not response.ok:
        return []
    payload = response.json() if response.content else []
    features: list[dict] = []
    for item in payload:
        try:
            lat = float(item.get("lat"))
            lon = float(item.get("lon"))
        except (TypeError, ValueError):
            continue
        label = item.get("display_name") or "Unknown"
        address = item.get("address") or {}
        region = (
            address.get("state")
            or address.get("county")
            or address.get("municipality")
            or address.get("city")
            or "Nepal"
        )
        features.append(_to_geojson_feature(lon, lat, label, region))
    return features


@transport_bp.route("/api/geocode", methods=["GET"])
@login_required
def transport_geocode():
    text = (request.args.get("text") or "").strip()
    if len(text) < 2:
        return jsonify({"features": []})

    local_matches = _local_place_features(text)
    if local_matches:
        return jsonify({"features": local_matches, "source": "local"})

    ors_key = (current_app.config.get("ORS_API_KEY") or "").strip()
    if ors_key:
        try:
            geocode_url = "https://api.openrouteservice.org/geocode/search"
            response = http_requests.get(
                geocode_url,
                params={
                    "api_key": ors_key,
                    "text": text,
                    "boundary.country": "NPL",
                    "size": 6,
                    "layers": "locality,street,venue,neighbourhood,region",
                },
                headers={"Authorization": ors_key, "Accept": "application/json"},
                timeout=3,
            )
            payload = response.json() if response.content else {}
            features = payload.get("features") or []
            if response.ok and features:
                return jsonify({"features": features, "source": "ors"})
        except Exception:
            current_app.logger.exception("Transport ORS geocode failed; trying nominatim fallback")

    try:
        features = _geocode_with_nominatim(text)
        return jsonify({"features": features, "source": "nominatim"})
    except Exception:
        current_app.logger.exception("Transport fallback geocode failed")
        return jsonify({"features": [], "source": "none"})


@transport_bp.route("/api/route", methods=["POST"])
@login_required
def transport_route():
    body = request.get_json(silent=True) or {}
    profile = (body.get("profile") or "driving-car").strip()
    origin = body.get("origin") or []
    destination = body.get("destination") or []

    if len(origin) != 2 or len(destination) != 2:
        return jsonify({"error": "Missing route coordinates."}), 400

    try:
        o_lng, o_lat = float(origin[0]), float(origin[1])
        d_lng, d_lat = float(destination[0]), float(destination[1])
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid route coordinates."}), 400

    ors_key = (current_app.config.get("ORS_API_KEY") or "").strip()
    if not ors_key:
        return jsonify({"error": "ORS API key is not configured"}), 400

    endpoint = f"https://api.openrouteservice.org/v2/directions/{profile}/geojson"
    try:
        response = http_requests.post(
            endpoint,
            json={"coordinates": [[o_lng, o_lat], [d_lng, d_lat]]},
            headers={
                "Authorization": ors_key,
                "Content-Type": "application/json",
                "Accept": "application/json, application/geo+json",
            },
            timeout=10,
        )
        payload = response.json() if response.content else {}
        if response.status_code == 403:
            return jsonify({"error": "Invalid ORS API key."}), 403
        if response.status_code == 404:
            return jsonify({"error": "No road route found between these locations."}), 404
        if not response.ok:
            reason = ((payload.get("error") or {}).get("message")) or "Routing failed"
            return jsonify({"error": f"Routing error: {reason}"}), response.status_code or 400

        features = payload.get("features") or []
        feature = features[0] if features else None
        summary = ((feature or {}).get("properties") or {}).get("summary") or {}
        distance_m = summary.get("distance")
        if not feature or distance_m is None:
            return jsonify({"error": "Routing error: ORS returned no route distance."}), 400

        return jsonify(
            {
                "distance_km": round(float(distance_m) / 1000.0, 4),
                "geometry": (feature.get("geometry") or {}).get("coordinates") or [],
                "source": "ors",
            }
        )
    except Exception:
        current_app.logger.exception("Transport route proxy failed")
        return jsonify({"error": "Could not reach ORS routing service. Check your connection or API key."}), 500


@transport_bp.route("/api/distance")
def get_distance():
    origin = request.args.get("origin", "").strip()
    destination = request.args.get("destination", "").strip()
    if not origin or not destination:
        return jsonify({"error": "Missing origin or destination"}), 400

    ors_key = current_app.config.get("ORS_API_KEY", "")
    if not ors_key:
        return jsonify({"error": "API key not configured"}), 400

    def extract_route_summary(route_json: dict) -> tuple[float | None, float | None]:
        """Support both ORS summary and segment-based response shapes."""
        features = route_json.get("features") or []
        if not features:
            return None, None
        properties = features[0].get("properties") or {}
        summary = properties.get("summary") or {}
        distance_m = summary.get("distance")
        duration_s = summary.get("duration")
        if distance_m is None or duration_s is None:
            segments = properties.get("segments") or []
            if segments:
                first_segment = segments[0] or {}
                distance_m = distance_m if distance_m is not None else first_segment.get("distance")
                duration_s = duration_s if duration_s is not None else first_segment.get("duration")
        return distance_m, duration_s

    try:
        geocode_url = "https://api.openrouteservice.org/geocode/search"
        origin_resp = http_requests.get(
            geocode_url,
            params={"text": origin, "api_key": ors_key},
            headers={"Authorization": ors_key, "Accept": "application/json"},
            timeout=5,
        )
        origin_json = origin_resp.json()
        origin_features = origin_json.get("features") or []
        if not origin_features:
            return jsonify({"error": "Origin not found"}), 400
        lon1, lat1 = origin_features[0]["geometry"]["coordinates"]

        destination_resp = http_requests.get(
            geocode_url,
            params={"text": destination, "api_key": ors_key},
            headers={"Authorization": ors_key, "Accept": "application/json"},
            timeout=5,
        )
        destination_json = destination_resp.json()
        destination_features = destination_json.get("features") or []
        if not destination_features:
            return jsonify({"error": "Destination not found"}), 400
        lon2, lat2 = destination_features[0]["geometry"]["coordinates"]

        directions_url = "https://api.openrouteservice.org/v2/directions/driving-car/geojson"
        body = {"coordinates": [[lon1, lat1], [lon2, lat2]]}
        dir_resp = http_requests.post(
            directions_url,
            json=body,
            params={"api_key": ors_key},
            headers={"Authorization": ors_key, "Accept": "application/json"},
            timeout=10,
        )
        dir_json = dir_resp.json()
        distance_m, duration_s = extract_route_summary(dir_json)
        if distance_m is None:
            return jsonify({"error": "Route not found"}), 400
        dist_km = distance_m / 1000
        mins = int(duration_s // 60) if duration_s is not None else None
        if mins is None:
            duration_text = ""
        else:
            hours = mins // 60
            rem_m = mins % 60
            if hours:
                duration_text = f"{hours} hr {rem_m} min"
            else:
                duration_text = f"{rem_m} min"

        return jsonify({"distance_km": round(dist_km, 1), "duration": duration_text})
    except Exception as exc:
        current_app.logger.error("ORS Distance lookup failed: %s", exc)
        return jsonify({"error": "Route not found"}), 400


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

    if not transport_mode:
        return jsonify({"success": False, "error": "Transport mode is required."}), 400
    try:
        distance_value = float(distance_km)
        co2_value = float(co2_kg)
    except (TypeError, ValueError):
        return jsonify({"success": False, "error": "Invalid distance or CO2 value."}), 400
    if distance_value <= 0:
        return jsonify({"success": False, "error": "Distance must be greater than zero."}), 400

    try:
        new_id, calculated_co2_kg = insert_transport_log(
            current_user.id,
            transport_mode,
            origin_name,
            destination_name,
            distance_value,
            co2_value,
        )
    except ValueError as e:
        current_app.logger.warning("insert_transport_log ValueError: %s", e)
        return jsonify({"success": False, "error": str(e)}), 400
    except Exception:
        current_app.logger.exception("insert_transport_log failed")
        return jsonify({"success": False, "error": "Failed to save trip. Please try again."}), 500

    try:
        alerts_controller.check_and_generate_alerts(current_user.id)
    except Exception:
        current_app.logger.exception("Alert generation failed after transport log")
    return jsonify(
        {
            "success": True,
            "trip_id": new_id,
            "co2_kg": round(float(calculated_co2_kg), 4),
            "trip": {
                "id": new_id,
                "transport_mode": transport_mode,
                "distance_km": round(distance_value, 4),
                "co2_kg": round(float(calculated_co2_kg), 4),
            },
        }
    )


@transport_bp.route("/transport/history", methods=["GET"])
@login_required
def transport_history():
    rows = get_transport_history(current_user.id, limit=10)
    output = []
    for row in rows:
        created_at = row.get("created_at")
        trip_date = row.get("trip_date")
        if isinstance(created_at, (datetime, date)):
            created_at_value = created_at.isoformat()
        else:
            created_at_value = created_at
        if isinstance(trip_date, (datetime, date)):
            trip_date_value = trip_date.isoformat()
        else:
            trip_date_value = trip_date
        output.append(
            {
                **row,
                "created_at": created_at_value,
                "trip_date": trip_date_value,
            }
        )
    return jsonify({"trips": output})


@transport_bp.route("/transport/stats", methods=["GET"])
@login_required
def transport_stats():
    return jsonify(get_transport_stats(current_user.id))
