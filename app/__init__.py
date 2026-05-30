"""EcoTrack AI Flask application factory."""
import time

import pymysql
from dotenv import load_dotenv
from flask import Flask, Response, redirect, request, url_for
from flask_login import current_user

from app.extensions import csrf, login_manager, mail, mysql, oauth
from app.models import auth_model
from app.models.user import User

pymysql.install_as_MySQLdb()


def create_app():
    """Create and configure the EcoTrack Flask app."""
    load_dotenv()

    app = Flask(__name__, static_folder="static", template_folder="templates")
    app.config.from_object("app.config.Config")
    app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0
    app.jinja_env.auto_reload = True
    app.config["TEMPLATES_AUTO_RELOAD"] = True
    app.config["STATIC_VERSION"] = str(int(time.time()))

    mysql.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)
    oauth.init_app(app)
    mail.init_app(app)
    oauth.register(
        name="google",
        client_id=app.config.get("GOOGLE_CLIENT_ID"),
        client_secret=app.config.get("GOOGLE_CLIENT_SECRET"),
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email profile"},
    )
    login_manager.login_view = "auth.login"
    login_manager.login_message = "Please log in to access the dashboard."
    login_manager.login_message_category = "warning"

    def ensure_user_profile_columns() -> None:
        """Add optional user profile columns if they don't exist yet."""
        cursor = mysql.connection.cursor()
        try:
            cursor.execute("SHOW COLUMNS FROM users LIKE 'username'")
            has_username = cursor.fetchone() is not None
            if not has_username:
                cursor.execute("ALTER TABLE users ADD COLUMN username VARCHAR(120) NULL")
            cursor.execute("SHOW COLUMNS FROM users LIKE 'display_name'")
            has_display_name = cursor.fetchone() is not None
            if not has_display_name:
                cursor.execute("ALTER TABLE users ADD COLUMN display_name VARCHAR(120) NULL")

            cursor.execute("SHOW COLUMNS FROM users LIKE 'avatar_url'")
            has_avatar = cursor.fetchone() is not None
            if not has_avatar:
                cursor.execute("ALTER TABLE users ADD COLUMN avatar_url VARCHAR(255) NULL")

            cursor.execute("SHOW COLUMNS FROM users LIKE 'google_id'")
            has_google_id = cursor.fetchone() is not None
            if not has_google_id:
                cursor.execute("ALTER TABLE users ADD COLUMN google_id VARCHAR(128) NULL")

            cursor.execute("SHOW COLUMNS FROM users LIKE 'oauth_provider'")
            has_oauth_provider = cursor.fetchone() is not None
            if not has_oauth_provider:
                cursor.execute("ALTER TABLE users ADD COLUMN oauth_provider VARCHAR(32) NULL")

            cursor.execute("SHOW INDEX FROM users WHERE Key_name = 'uq_users_google_id'")
            has_google_unique_idx = cursor.fetchone() is not None
            if not has_google_unique_idx:
                cursor.execute(
                    "CREATE UNIQUE INDEX uq_users_google_id ON users (google_id)"
                )

            if (
                (not has_username)
                or (not has_display_name)
                or (not has_avatar)
                or (not has_google_id)
                or (not has_oauth_provider)
                or (not has_google_unique_idx)
            ):
                mysql.connection.commit()
            cursor.execute("UPDATE users SET username = LOWER(REPLACE(SUBSTRING_INDEX(email, '@', 1), '.', '_')) WHERE username IS NULL OR username = ''")
            cursor.execute("UPDATE users SET display_name = COALESCE(display_name, name) WHERE display_name IS NULL OR display_name = ''")
            cursor.execute("SHOW INDEX FROM users WHERE Key_name = 'uq_users_username'")
            has_username_unique_idx = cursor.fetchone() is not None
            if not has_username_unique_idx:
                cursor.execute("CREATE UNIQUE INDEX uq_users_username ON users (username)")
            mysql.connection.commit()
        finally:
            cursor.close()

    def ensure_chat_tables() -> None:
        """Create chat history storage if it doesn't exist yet."""
        cursor = mysql.connection.cursor()
        try:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS chat_history (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT NOT NULL,
                    role VARCHAR(16) NOT NULL,
                    content TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    INDEX idx_chat_user (user_id),
                    INDEX idx_chat_created_at (created_at),
                    CONSTRAINT fk_chat_user FOREIGN KEY (user_id)
                        REFERENCES users(id) ON DELETE CASCADE
                )
                """
            )
            mysql.connection.commit()
        finally:
            cursor.close()

    def ensure_account_tables() -> None:
        cursor = mysql.connection.cursor()
        try:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS user_preferences (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT NOT NULL UNIQUE,
                    default_view VARCHAR(24) NOT NULL DEFAULT 'personal',
                    co2_unit VARCHAR(24) NOT NULL DEFAULT 'kg',
                    date_format VARCHAR(24) NOT NULL DEFAULT 'DD/MM/YYYY',
                    is_public TINYINT(1) NOT NULL DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    CONSTRAINT fk_user_preferences_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                )
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS user_notifications (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT NOT NULL UNIQUE,
                    weekly_summary TINYINT(1) NOT NULL DEFAULT 1,
                    alert_notifications TINYINT(1) NOT NULL DEFAULT 1,
                    goal_notifications TINYINT(1) NOT NULL DEFAULT 1,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    CONSTRAINT fk_user_notifications_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                )
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS support_tickets (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT NOT NULL,
                    subject VARCHAR(120) NOT NULL,
                    message TEXT NOT NULL,
                    status VARCHAR(24) NOT NULL DEFAULT 'open',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    CONSTRAINT fk_support_tickets_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                )
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS user_activity (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT NOT NULL,
                    category VARCHAR(64) NOT NULL,
                    co2_kg DECIMAL(10,2) NOT NULL DEFAULT 0.00,
                    activity_date DATE NULL,
                    notes TEXT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    INDEX idx_user_activity_user_created (user_id, created_at),
                    CONSTRAINT fk_user_activity_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                )
                """
            )
            mysql.connection.commit()
        finally:
            cursor.close()

    with app.app_context():
        ensure_user_profile_columns()
        ensure_chat_tables()
        ensure_account_tables()

    @login_manager.user_loader
    def load_user(user_id: str):
        row = auth_model.fetch_user_by_id(user_id)
        return User.from_row(row) if row else None

    from app.routes.ai import ai_bp
    from app.routes.account import account_bp
    from app.routes.chatbot import chat_api_bp, chatbot_bp
    from app.routes.dashboard import dashboard_bp
    from app.routes.environment import environment_bp
    from app.routes.footprint import footprint_bp
    from app.routes.industry import industry_bp
    from app.routes.legal import legal_bp
    from app.routes.monthly_trends import monthly_trends_bp
    from app.routes.reports import reports_bp
    from app.routes.simulation import simulation_bp
    from app.routes.auth import auth_bp
    from app.routes.weather import weather_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(footprint_bp)
    app.register_blueprint(ai_bp)
    app.register_blueprint(account_bp)
    app.register_blueprint(industry_bp)
    app.register_blueprint(legal_bp)
    app.register_blueprint(monthly_trends_bp)
    app.register_blueprint(environment_bp)
    app.register_blueprint(simulation_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(chatbot_bp)
    app.register_blueprint(chat_api_bp)
    app.register_blueprint(weather_bp)

    @app.before_request
    def prevent_auth_pages_for_logged_in_users():
        if not current_user.is_authenticated:
            return None
        blocked_endpoints = {
            "auth.login",
            "auth.register",
            "auth.signup",
            "auth.forgot_password",
            "auth.reset_password",
            "dashboard.landing",
        }
        if request.endpoint in blocked_endpoints:
            return redirect(url_for("dashboard.dashboard"))
        return None

    @app.context_processor
    def inject_static_version():
        return {
            "static_version": app.config.get("STATIC_VERSION", "dev"),
            "current_user": current_user,
        }

    @app.after_request
    def disable_response_cache(response: Response):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
        return response

    return app

