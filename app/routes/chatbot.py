from flask import Blueprint, jsonify

chatbot_bp = Blueprint("chatbot", __name__, url_prefix="/chatbot")
chat_api_bp = Blueprint("chat_api", __name__, url_prefix="/api/chatbot")


@chatbot_bp.get("/")
def index():
    return "Chatbot module"


@chat_api_bp.get("/health")
def health():
    return jsonify({"status": "ok"})
