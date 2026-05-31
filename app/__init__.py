from flask import Flask, app
from app.extensions import login_manager, csrf, mail, bcrypt, mysql, oauth
from app.models.user import User
from app.utils.db import get_db_connection
import os


def create_app():
    app = Flask(__name__)
    
    app.config.from_object("app.config.Config")
    SECRET_KEY = os.getenv("SECRET_KEY")
    
    print(app.url_map)

    login_manager.init_app(app)
    csrf.init_app(app)
    mail.init_app(app)
    login_manager.login_view = "auth.login"
    oauth.init_app(app)
    
    
    # Google OAuth
    oauth.register(
        name="google",
        client_id=app.config["GOOGLE_CLIENT_ID"],
        client_secret=app.config["GOOGLE_CLIENT_SECRET"],
        access_token_url="https://oauth2.googleapis.com/token",
        authorize_url="https://accounts.google.com/o/oauth2/auth",
        api_base_url="https://www.googleapis.com/oauth2/v1/",
        client_kwargs={
            "scope": "openid email profile"
        }
    )
    
    

    from app.routes.main_routes import dashboard_bp
    from app.routes.auth import auth_bp
    from app.routes.legal import legal_bp
    from app.routes.dashboards import dashboards_bp
    from app.routes.account import account_bp
    from app.routes.chatbot import chatbot_bp
    from app.routes.footprint import footprint_bp

    app.register_blueprint(dashboard_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(legal_bp)
    app.register_blueprint(dashboards_bp)
    app.register_blueprint(account_bp)
    app.register_blueprint(chatbot_bp)
    app.register_blueprint(footprint_bp, url_prefix="/footprint")


    return app


# USER LOADER (ONLY ONE)
@login_manager.user_loader        
def get_user_by_id(user_id):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute(
        "SELECT id, username, email, password, role FROM users WHERE id=%s",
        (user_id,)
    )
    data = cursor.fetchone()
    cursor.close()
    conn.close()

    if data:
        return User(
            id=data["id"],
            username=data["username"],
            email=data["email"],
            password=data["password"],
            role=data["role"]
        )
    return None