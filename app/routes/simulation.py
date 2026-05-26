from flask import Blueprint, render_template

simulation_bp = Blueprint("simulation", __name__, url_prefix="/simulation")


@simulation_bp.get("/")
def simulator():
    return render_template("simulation/simulator.html")


@simulation_bp.get("/goals")
def goals():
    return render_template("simulation/goals.html")
