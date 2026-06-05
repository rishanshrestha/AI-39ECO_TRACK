from flask import Blueprint, current_app, jsonify, render_template, request
from flask_login import current_user, login_required
import requests as http_requests

from app.models.transport_model import (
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
    )


@transport_bp.route("/api/distance")
def get_distance():
    origin = request.args.get("origin", "").strip()
    destination = request.args.get("destination", "").strip()
    if not origin or not destination:
        return jsonify({"error": "Missing origin or destination"}), 400

    api_key = current_app.config.get("GOOGLE_MAPS_API_KEY", "")
    if not api_key:
        return jsonify({"error": "API key not configured"}), 400

    try:
        resp = http_requests.get(
            "https://maps.googleapis.com/maps/api/distancematrix/json",
            params={
                "origins": origin,
                "destinations": destination,
                "key": api_key,
                "units": "metric",
            },
            timeout=5,
        )
        data = resp.json()
        element = data.get("rows", [{}])[0].get("elements", [{}])[0]
        if element.get("status") == "OK":
            dist_km = element["distance"]["value"] / 1000
            duration = element["duration"]["text"]
            return jsonify({"distance_km": round(dist_km, 1), "duration": duration})
        return jsonify({"error": "Route not found"}), 400
    except Exception as exc:
        current_app.logger.error("Distance lookup failed: %s", exc)
        return jsonify({"error": "Route not found"}), 400


@transport_bp.route("/api/log-transport", methods=["POST"])
@login_required
def log_transport():
    body = request.get_json(silent=True) or {}
    transport_mode = body.get("transport_mode", "")
    distance_km = body.get("distance_km", 0)
    co2_kg = body.get("co2_kg", 0)
    route_label = body.get("route_label", "")
    if not transport_mode:
        return jsonify({"error": "Missing required fields"}), 400
    try:
        distance_value = float(distance_km)
    except (TypeError, ValueError):
        return jsonify({"error": "Missing required fields"}), 400
    if distance_value <= 0:
        return jsonify({"error": "Missing required fields"}), 400

    new_id = insert_transport_log(
        current_user.id,
        transport_mode,
        distance_value,
        float(co2_kg),
        route_label,
    )
    return jsonify({"success": True, "id": new_id})
