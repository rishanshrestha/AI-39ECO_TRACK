from __future__ import annotations
from flask import request, jsonify, render_template, flash
from flask_login import current_user

from app.controllers import electricity_controller


def index():
    return render_template("footprint/carbon_overview.html")


def electricity():
    return electricity_controller.electricity_home()


def transport():
    return render_template("footprint/transport.html")


def food():
    return render_template("footprint/food.html")


def trends():
    return render_template("footprint/trends.html")


