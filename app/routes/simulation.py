from flask import Blueprint, render_template, request, redirect, url_for

simulation_bp = Blueprint("simulation", __name__, url_prefix="/simulation")


# Mock data (replaces database)
MOCK_GOALS = [
    {
        "id": 1,
        "category": "co2",
        "title": "Reduce CO₂ usage",
        "target_value": 500,
        "current_value": 300,
        "deadline": "2026-12-31",
        "priority": "high"
    },
    {
        "id": 2,
        "category": "electricity",
        "title": "Save electricity",
        "target_value": 200,
        "current_value": 120,
        "deadline": "2026-10-01",
        "priority": "medium"
    }
]


@simulation_bp.route("/goals")
def goals():
    # frontend-only: no database, just mock data
    return render_template("simulation/goals.html", goals=MOCK_GOALS)


@simulation_bp.route("/simulator")
def simulator():
    # Keep the legacy sidebar endpoint working by serving the same goals view.
    return render_template("simulation/goals.html", goals=MOCK_GOALS)


@simulation_bp.route("/goals/create", methods=["GET", "POST"])
def create_goal():

    placeholders_map = {
        "co2": {"target": "e.g. 500 kg CO₂/month", "current": "e.g. 300 kg CO₂/month"},
        "electricity": {"target": "e.g. 200 kWh/month", "current": "e.g. 120 kWh/month"},
        "waste": {"target": "e.g. 100 kg/month", "current": "e.g. 60 kg/month"},
        "water": {"target": "e.g. 50 L/month", "current": "e.g. 30 L/month"},
    }

    selected_category = request.values.get("category", "co2")
    if selected_category not in placeholders_map:
        selected_category = "co2"

    placeholders = placeholders_map[selected_category]

    # frontend-only: no saving to DB
    if request.method == "POST":
        return redirect(url_for("simulation.goals"))

    return render_template(
        "simulation/create_goal.html",
        selected_category=selected_category,
        placeholders=placeholders
    )
