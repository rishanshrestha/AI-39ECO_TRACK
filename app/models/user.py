"""Application auth user model for Flask-Login."""
from __future__ import annotations

from flask_login import UserMixin


class User(UserMixin):
    """Simple user wrapper backed by the MySQL users table."""

    def __init__(
        self,
        user_id: int,
        username: str,
        email: str = "",
        plan: str | None = None,
        display_name: str | None = None,
        avatar_url: str | None = None,
    ):
        self.id = str(user_id)
        self.username = username or "User"
        self.display_name = display_name or self.username
        self.email = email or ""
        self.plan = plan
        self.avatar_url = avatar_url or ""

    @classmethod
    def from_row(cls, row: dict) -> "User":
        username = row.get("username") or row.get("name") or "User"
        display_name = row.get("display_name") or row.get("name") or username
        return cls(
            user_id=row.get("id") or 0,
            username=username,
            email=row.get("email", ""),
            plan=row.get("plan"),
            display_name=display_name,
            avatar_url=row.get("avatar_url"),
        )
        
        
        
# Relationship to transport footprint records
    def get_transport_footprints(self, mysql) -> list[dict]:
        conn = mysql.connection
        cursor = conn.cursor()

        cursor.execute("""
            SELECT *
            FROM transport_footprint
            WHERE user_id = %s
            ORDER BY id DESC
        """, (self.id,))

        records = cursor.fetchall()
        cursor.close()

        return records        
