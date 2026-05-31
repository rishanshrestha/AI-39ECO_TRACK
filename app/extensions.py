from flask_login import LoginManager
from flask_bcrypt import Bcrypt
from flask_mysqldb import MySQL
from app.utils.db import get_db_connection
from flask_wtf.csrf import CSRFProtect
from flask_mail import Mail
from authlib.integrations.flask_client import OAuth

csrf = CSRFProtect()

login_manager = LoginManager()
login_manager.login_view = "auth.login"
bcrypt = Bcrypt()
mysql = MySQL()
mail = Mail()

oauth = OAuth()
google = None
