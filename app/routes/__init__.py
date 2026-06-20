from flask import Flask

from app.controllers.transport_controller import transport_bp
from app.routes.auth import auth_bp

def create_app():
    app = Flask(__name__)

    app.register_blueprint(auth_bp)
    app.register_blueprint(transport_bp)

    return app