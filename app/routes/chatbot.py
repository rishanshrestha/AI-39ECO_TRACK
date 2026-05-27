from flask import Blueprint

from app.controllers import chatbot_controller

chatbot_bp = Blueprint("chatbot", __name__, url_prefix="/chatbot")
chat_api_bp = Blueprint("chat_api", __name__, url_prefix="/api/chatbot")


@chatbot_bp.get("/")
def index():
    return chatbot_controller.index()


@chat_api_bp.get("/health")
def health():
    return chatbot_controller.health()
