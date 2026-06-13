from flask import Blueprint, render_template, request, redirect, url_for
from app.extensions import mysql

simulation_bp = Blueprint("simulation", __name__, url_prefix="/simulation")


@simulation_bp.route("/goals")
def goals():
    cursor = mysql.connection.cursor()
    cursor.execute("SELECT * FROM goals")
    all_goals = cursor.fetchall()
    cursor.close()

    return render_template("goals.html", goals=all_goals)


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

    if request.method == "POST":

        category = request.form.get("category")
        title = request.form.get("title")
        target_value = request.form.get("target_value")
        current_value = request.form.get("current_value") or "0"
        deadline = request.form.get("deadline")
        priority = request.form.get("priority")

        try:
            target_value = float(target_value)
            current_value = float(current_value)
        except:
            target_value = 0.0
            current_value = 0.0

        cursor = mysql.connection.cursor()

        cursor.execute("""
            INSERT INTO goals
            (user_id, category, title, target_value, current_value, deadline, priority)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
             """, (
                  1,
                  category,
                  title,
                  target_value,
                  current_value,
                  deadline,
                  priority
             ))

        mysql.connection.commit()
        cursor.close()

        return redirect(url_for("simulation.goals"))

    return render_template(
        "create_goal.html",
        selected_category=selected_category,
        placeholders=placeholders
    )