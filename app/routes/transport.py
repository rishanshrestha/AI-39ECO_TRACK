from flask import Blueprint, jsonify, redirect
from flask_login import login_required

transport_bp = Blueprint("transport", __name__, url_prefix="/transport")


@transport_bp.route("/", methods=["GET"])
@login_required
def transport_home():
    return redirect("/footprint/transport", code=302)


@transport_bp.route("/calculate", methods=["POST"])
@login_required
def transport_calculate():
    return jsonify({"error": "Deprecated endpoint. Use /footprint/transport."}), 410


@transport_bp.route("/log", methods=["POST"])
@login_required
def transport_log():
    return jsonify({"error": "Deprecated endpoint. Use /footprint/api/log-transport."}), 410


@transport_bp.route("/history", methods=["GET"])
@login_required
def transport_history():
    return jsonify({"error": "Deprecated endpoint. Use /footprint/transport."}), 410
