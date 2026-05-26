from flask import Blueprint, render_template

footprint_bp = Blueprint("footprint", __name__, url_prefix="/footprint")


@footprint_bp.get("/")
def index():
    return render_template("footprint/index.html")


@footprint_bp.get("/electricity")
def electricity():
    return render_template("footprint/electricity.html")


@footprint_bp.get("/transport")
def transport():
    return render_template("footprint/transport.html")


@footprint_bp.get("/food")
def food():
    return render_template("footprint/food.html")


@footprint_bp.get("/trends")
def trends():
    return render_template("footprint/trends.html")
