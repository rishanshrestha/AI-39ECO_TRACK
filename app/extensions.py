import mysql.connector
from mysql.connector import Error
from flask import g, current_app


def get_db():
    """
    Create MySQL database connection
    """

    if "db" not in g:
        try:
            g.db = mysql.connector.connect(
                host=current_app.config["MYSQL_HOST"],
                user=current_app.config["MYSQL_USER"],
                password=current_app.config["MYSQL_PASSWORD"],
                database=current_app.config["MYSQL_DB"],
                port=current_app.config["MYSQL_PORT"]
            )

            print("✅ MySQL Connected Successfully")

        except Error as e:
            print(f"❌ MySQL Connection Error: {e}")
            return None

    return g.db


def close_db(e=None):
    """
    Close database connection
    """

    db = g.pop("db", None)

    if db is not None and db.is_connected():
        db.close()
        print("🔒 MySQL Connection Closed")


def init_app(app):
    """
    Register database close function with Flask app
    """

    app.teardown_appcontext(close_db)