from flask import Blueprint

from app.controllers import simulation_controller

simulation_bp = Blueprint("simulation", __name__, url_prefix="/simulation")


@simulation_bp.get("/")
def simulator():
    return simulation_controller.simulator()


@simulation_bp.get("/goals")
def goals():
    return simulation_controller.goals()
