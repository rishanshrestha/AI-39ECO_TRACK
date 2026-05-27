from flask import jsonify


def index():
    return "Chatbot module"


def health():
    return jsonify({"status": "ok"})
