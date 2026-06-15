from __future__ import annotations
from flask import request, jsonify, render_template, flash
from flask_login import current_user


def index():
    return render_template("footprint/index.html")


def electricity():
    return render_template("footprint/electricity.html")


def transport():
    return render_template("footprint/transport.html")


def food():
    return render_template("footprint/food.html")


def trends():
    return render_template("footprint/trends.html")


