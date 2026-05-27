from flask import Blueprint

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
