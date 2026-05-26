from flask import Blueprint, jsonify

weather_bp = Blueprint("weather", __name__, url_prefix="/weather")


@weather_bp.get("/health")
def health():
    return jsonify({"status": "ok"})
