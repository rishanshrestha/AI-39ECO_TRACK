from flask import Blueprint

from app.controllers import legal_controller

legal_bp = Blueprint("legal", __name__)


@legal_bp.get("/faq")
def faq():
    return legal_controller.faq()


@legal_bp.get("/privacy")
def privacy():
    return legal_controller.privacy()


@legal_bp.get("/terms")
def terms():
    return legal_controller.terms()


@legal_bp.get("/cookies")
def cookies():
    return legal_controller.cookies()
