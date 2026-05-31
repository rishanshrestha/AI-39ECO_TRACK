from flask import Blueprint, render_template, request, jsonify, session
from app.models.carbon_footprint import TransportFootprint
from app.utils.db import get_db_connection
from app.services.footprint_service import calculate_transport_footprint

footprint_bp = Blueprint("calculate_footprint", __name__)

@footprint_bp.route("/footprint")
def calculate_footprint():

    transport = float(request.form.get("transport", 0))
    electricity = float(request.form.get("electricity", 0))
    food = float(request.form.get("food", 0))

    total = transport + electricity + food

    # Numeric score (0-100)
    score = min(100, round(total))

    if score <= 30:
        score_label = "Excellent"
    elif score <= 60:
        score_label = "Good"
    elif score <= 80:
        score_label = "Average"
    else:
        score_label = "High"

    return render_template(
        "footprint/index.html",
        transport=transport,
        electricity=electricity,
        food=food,
        total=total,
        score=score,
        score_label=score_label
    )

  
@footprint_bp.route("/transport", methods=["GET", "POST"])
def transport():

    result = None

    if request.method == "POST":

        distance = float(
            request.form.get("transport", 0)
        )

        result = calculate_transport_footprint(
            distance
        )

    return render_template(
        "footprint/transport.html",
        result=result
    )
    
    
    
