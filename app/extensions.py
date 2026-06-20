"""Shared Flask extensions."""
from __future__ import annotations
import pymysql
from authlib.integrations.flask_client import OAuth
from flask import g 
from flask_login import LoginManager
from flask_mail import Mail
from flask_wtf.csrf import CSRFProtect




class PyMySQLCompat:
    """Small Flask extension exposing mysql.connection like flask-mysqldb."""

    def __init__(self) -> None:
        self.app = None

    def init_app(self, app) -> None:
        self.app = app
        app.teardown_appcontext(self._teardown_connection)

    def _connect(self):
        if not self.app:
            raise RuntimeError("PyMySQLCompat is not initialized. Call init_app(app) first.")
        return pymysql.connect(
            host=self.app.config.get("MYSQL_HOST", "localhost"),
            user=self.app.config.get("MYSQL_USER", "root"),
            password=self.app.config.get("MYSQL_PASSWORD", "root"),
            database=self.app.config.get("MYSQL_DB", "ecotrack_ai"),
            port=int(self.app.config.get("MYSQL_PORT", 3306)),
            cursorclass=pymysql.cursors.DictCursor,
            autocommit=False,
            charset="utf8mb4",
        )
    

    @property
    def connection(self):
        conn = getattr(g, "_mysql_conn", None)
        if conn is None or not getattr(conn, "open", False):
            conn = self._connect()
            g._mysql_conn = conn
        return conn

    @staticmethod
    def _teardown_connection(_error=None) -> None:
        conn = getattr(g, "_mysql_conn", None)
        if conn is not None:
            conn.close()
            g._mysql_conn = None


mysql = PyMySQLCompat()
login_manager = LoginManager()
oauth = OAuth()
mail = Mail()
csrf = CSRFProtect()
