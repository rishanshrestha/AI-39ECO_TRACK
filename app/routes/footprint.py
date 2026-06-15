from __future__ import annotations

from flask import Blueprint, render_template, request, jsonify
from flask_login import login_required
from app.controllers import footprint_controller

footprint_bp = Blueprint("footprint", __name__, url_prefix="/footprint")


@footprint_bp.get("/")
def index():
    return footprint_controller.index()


@footprint_bp.get("/electricity")
def electricity():
    return footprint_controller.electricity()


@footprint_bp.get("/transport")
def transport():
    return footprint_controller.transport()


@footprint_bp.get("/food")
def food():
    return footprint_controller.food()


@footprint_bp.get("/trends")
def trends():
    return footprint_controller.trends()


@footprint_bp.route("/live-calculator")
@login_required
def live_calculator():
    return render_template("footprint/live_calculator.html")


