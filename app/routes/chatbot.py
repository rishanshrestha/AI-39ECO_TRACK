from flask import Blueprint
from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from flask_login import current_user
from app.controllers import chatbot_controller
from app.routes.main_routes import login_required

chatbot_bp = Blueprint("chatbot", __name__, url_prefix="/chatbot")

@chatbot_bp.route("/chatbot")
def chatbot():
    userid = current_user.id


@chatbot_bp.get("/health")
def health():
    return chatbot_controller.health()
