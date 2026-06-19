from flask import Blueprint, redirect, url_for
from flask_login import login_required

from app.extensions import csrf
from app.controllers import simulation_controller

simulation_bp = Blueprint("simulation", __name__)


@simulation_bp.get("/simulation")
@login_required
def simulator_legacy():
    return redirect(url_for("simulation.simulator"))


@simulation_bp.get("/simulator")
@simulation_bp.get("/scenario-simulator")
@login_required
def simulator():
    return simulation_controller.simulator()


@simulation_bp.get("/simulate")
@login_required
def simulate_habit_changes():
    return simulation_controller.simulate_habit_changes()


@simulation_bp.post("/api/simulate")
@csrf.exempt
@login_required
def simulate_api():
    return simulation_controller.simulate_api()


@simulation_bp.get("/simulation/goals")
@login_required
def goals():
    return simulation_controller.goals()
