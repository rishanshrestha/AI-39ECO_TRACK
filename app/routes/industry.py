from flask import Blueprint, jsonify, request, render_template, redirect, flash, url_for
from app.controllers import industry_controller
from app.extensions import mysql
from app.models.industry_emission import save_fuel_record

from app.controllers.industry_controller import (
    emission
    
)

industry_bp = Blueprint("industry", __name__, url_prefix="/industry")


@industry_bp.get("/")
def dashboard():
    return industry_controller.dashboard()


@industry_bp.route("/fuel")
def fuel():
    return industry_controller.fuel()


@industry_bp.route("/risk")
def risk():

    data = industry_controller.calculate_risk_monitor()

    return render_template(
        "industry/risk_monitor.html",
        **data
    )

    


@industry_bp.route("/fuel/save", methods=["POST"])
def save_fuel():

    data = request.get_json(silent=True) or request.form.to_dict()

    fuel_id = save_fuel_record(data)

    # AJAX request
    if request.is_json:
        return jsonify({
            "success": True,
            "fuel_id": fuel_id
        })

    # Normal form request
    flash("Fuel record saved successfully!", "success")
    return redirect(url_for("industry.fuel"))


@industry_bp.route("/intensity", methods=["GET"])
def intensity():
    return industry_controller.emission()


@industry_bp.route("/compliance",  methods=["GET"])
def compliance():
    return industry_controller.compliance_dashboard()

\





                   



