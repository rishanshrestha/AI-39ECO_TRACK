from flask import Flask

# Import routes
from app.routes.carbon import carbon_bp

def create_app():

    app = Flask(__name__)

    # app registration
    app.register_blueprint(carbon_bp)
    

    return app