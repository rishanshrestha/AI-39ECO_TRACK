import hashlib

from app.extensions import login_manager
from app.utils.db import get_db_connection
from flask_login import UserMixin

class User(UserMixin):
    def __init__(self, user_data=None, id=None, username=None, email=None, password=None, role=None):
        # Accept either a dict (user_data) or explicit keyword args
        if user_data:
            self.id = str(user_data["id"])   # Flask-Login requires string ID
            self.username = user_data.get("username")
            self.email = user_data.get("email")
            self.password = user_data.get("password")
            self.role = user_data.get("role")
        else:
            self.id = str(id) if id is not None else None
            self.username = username
            self.email = email
            self.password = password
            self.role = role
            
    @staticmethod
    def find_by_email(email):
        conn = get_db_connection()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("SELECT * FROM users WHERE email=%s", (email,))
        user = cursor.fetchone()

        cursor.close()
        conn.close()

        return user

    @staticmethod
    def update_password(email, new_password):
        conn = get_db_connection()
        cursor = conn.cursor()

        # hash password (important)
        hashed_password = hashlib.sha256(new_password.encode()).hexdigest()

        cursor.execute(
            "UPDATE users SET password=%s WHERE email=%s",
            (hashed_password, email)
        )

        conn.commit()
        cursor.close()
        conn.close()        
            
def get_id(self):
    return str(self.id)
    
    
def get_user_by_email(email):

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute(
        "SELECT * FROM users WHERE email=%s",
        (email,)
    )

    user = cursor.fetchone()

    cursor.close()
    conn.close()

    return user


def get_user_by_id(user_id):

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    cursor.execute(
        "SELECT * FROM users WHERE id=%s",
        (user_id,)
    )

    user = cursor.fetchone()

    cursor.close()
    conn.close()

    return user



@staticmethod
def update_profile(user_id, username, email):
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute(
      """
        UPDATE users
        SET username=%s, email=%s
        WHERE id=%s
    """,
        (username, email, user_id)
    )

    conn.commit()
    cursor.close()
    conn.close()



def create_google_user(username, email):

    conn = get_db_connection()
    cursor = conn.cursor()

    query = """
        INSERT INTO users
        (username, email, password, role, google_account)
        VALUES (%s, %s, %s, %s, %s)
    """

    values = (
        username,
        email,
        "",
        "user",
        1
    )

    cursor.execute(query, values)

    conn.commit()

    user_id = cursor.lastrowid

    cursor.close()
    conn.close()

    return user_id    


# relationship
transport_footprints = [] # This will hold TransportFootprint instances related to the user




