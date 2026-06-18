from __future__ import annotations

from flask import Blueprint, jsonify, render_template, request
from flask_login import current_user, login_required

from app.controllers.simulator_controller import SimulatorController
from app.extensions import csrf


simulator_bp = Blueprint("simulator", __name__, url_prefix="/simulator")
controller = SimulatorController()


def _user_id() -> int:
    return int(current_user.id)


@simulator_bp.get("")
@simulator_bp.get("/")
@login_required
def index():
    user_id = _user_id()
    current_averages = controller.get_current_averages(user_id)
    initial_payload = controller.simulate(user_id, 0, "omnivore", 0, 0)
    return render_template(
        "simulator.html",
        current_averages=current_averages,
        initial_payload=initial_payload,
        fuel_cost_per_kg_co2=controller._fuel_cost_rate(),
    )


@simulator_bp.get("/averages")
@login_required
def averages():
    return jsonify(controller.get_current_averages(_user_id()))


@simulator_bp.post("/simulate")
@csrf.exempt
@login_required
def simulate():
    body = request.get_json(silent=True) or {}
    try:
        payload = controller.simulate(
            _user_id(),
            body.get("car_pct", 0),
            body.get("diet_type", "omnivore"),
            body.get("electricity_pct", 0),
            body.get("transit_days", 0),
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify(payload)
