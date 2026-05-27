"""Authentication routes for EcoTrack AI."""
from flask import Blueprint

from app.controllers import auth_controller

auth_bp = Blueprint("auth", __name__)
auth_controller.bind_routes(auth_bp)
