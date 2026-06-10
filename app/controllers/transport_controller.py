from flask import Blueprint, current_app, jsonify, render_template, request
from flask_login import current_user, login_required
import requests as http_requests

from app.controllers import alerts_controller
from app.models.transport_model import (
    get_transport_history,
    get_transport_stats,
    get_recent_logs,
    get_today_co2,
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


@transport_bp.route("/transport")
@login_required
def transport():
    uid = current_user.id
    logs = get_recent_logs(uid, 20)
    today_co2 = get_today_co2(uid)
    total_trips = get_total_trips(uid)
    co2_saved = get_co2_saved(uid)
    return render_template(
        "footprint/transport.html",
        logs=logs,
        today_co2=round(today_co2, 3),
        total_trips=total_trips,
        co2_saved=round(co2_saved, 3),
        ors_api_key=(current_app.config.get("ORS_API_KEY") or "").strip(),
    )


@transport_bp.route("/api/ors-key", methods=["GET"])
@login_required
def get_ors_key():
    ors_key = (current_app.config.get("ORS_API_KEY") or "").strip()
    if not ors_key:
        return jsonify({"error": "ORS_API_KEY is not configured"}), 400
    return jsonify({"api_key": ors_key})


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
    transport_mode = body.get("transport_mode", "") or body.get("mode", "")
    distance_km = body.get("distance_km", 0)
    co2_kg = body.get("co2_kg", 0)
    origin_name = body.get("origin_name", "")
    destination_name = body.get("destination_name", "")
    if not transport_mode:
        return jsonify({"error": "Missing required fields"}), 400
    try:
        distance_value = float(distance_km)
        co2_value = float(co2_kg)
    except (TypeError, ValueError):
        return jsonify({"error": "Missing required fields"}), 400
    if distance_value <= 0:
        return jsonify({"error": "Missing required fields"}), 400

    new_id = insert_transport_log(
        current_user.id,
        transport_mode,
        origin_name,
        destination_name,
        distance_value,
        co2_value,
    )
    try:
        alerts_controller.check_and_generate_alerts(current_user.id)
    except Exception:
        current_app.logger.exception("Alert generation failed after transport log")
    stats = get_transport_stats(current_user.id)
    return jsonify({"success": True, "id": new_id, "stats": stats})


@transport_bp.route("/transport/history", methods=["GET"])
@login_required
def transport_history():
    rows = get_transport_history(current_user.id, limit=10)
    output = []
    for row in rows:
        created_at = row.get("created_at")
        output.append(
            {
                **row,
                "created_at": created_at.isoformat() if created_at else None,
            }
        )
    return jsonify({"trips": output})


@transport_bp.route("/transport/stats", methods=["GET"])
@login_required
def transport_stats():
    return jsonify(get_transport_stats(current_user.id))
