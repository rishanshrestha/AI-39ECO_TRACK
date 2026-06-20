"""Account and settings data access helpers."""
from __future__ import annotations

from app.extensions import mysql


def create_cursor():
    return mysql.connection.cursor()


def commit() -> None:
    mysql.connection.commit()


def rollback() -> None:
    mysql.connection.rollback()


def fetch_user_account(user_id: int | str):
    cursor = create_cursor()
    try:
        cursor.execute(
            """
            SELECT id, name, display_name, email, username, avatar_url, password
            FROM users
            WHERE id = %s
            LIMIT 1
            """,
            (user_id,),
        )
        return cursor.fetchone()
    finally:
        cursor.close()


def username_taken(username: str, current_user_id: int | str) -> bool:
    cursor = create_cursor()
    try:
        cursor.execute(
            "SELECT id FROM users WHERE username = %s AND id <> %s LIMIT 1",
            (username, current_user_id),
        )
        return cursor.fetchone() is not None
    finally:
        cursor.close()


def update_profile(user_id: int | str, display_name: str, username: str, avatar_url: str | None = None) -> None:
    cursor = create_cursor()
    try:
        if avatar_url:
            cursor.execute(
                """
                UPDATE users
                SET display_name = %s, name = %s, username = %s, avatar_url = %s
                WHERE id = %s
                """,
                (display_name, display_name, username, avatar_url, user_id),
            )
        else:
            cursor.execute(
                """
                UPDATE users
                SET display_name = %s, name = %s, username = %s
                WHERE id = %s
                """,
                (display_name, display_name, username, user_id),
            )
        commit()
    finally:
        cursor.close()


def fetch_preferences(user_id: int | str):
    cursor = create_cursor()
    try:
        cursor.execute("SELECT * FROM user_preferences WHERE user_id = %s LIMIT 1", (user_id,))
        return cursor.fetchone()
    finally:
        cursor.close()


def upsert_preferences(user_id: int | str, default_view: str, co2_unit: str, date_format: str) -> None:
    cursor = create_cursor()
    try:
        cursor.execute(
            """
            INSERT INTO user_preferences (user_id, default_view, co2_unit, date_format)
            VALUES (%s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                default_view = VALUES(default_view),
                co2_unit = VALUES(co2_unit),
                date_format = VALUES(date_format),
                updated_at = CURRENT_TIMESTAMP
            """,
            (user_id, default_view, co2_unit, date_format),
        )
        commit()
    finally:
        cursor.close()


def fetch_notifications(user_id: int | str):
    cursor = create_cursor()
    try:
        cursor.execute("SELECT * FROM user_notifications WHERE user_id = %s LIMIT 1", (user_id,))
        return cursor.fetchone()
    finally:
        cursor.close()


def upsert_notifications(user_id: int | str, weekly_summary: int, alert_notifications: int, goal_notifications: int) -> None:
    cursor = create_cursor()
    try:
        cursor.execute(
            """
            INSERT INTO user_notifications (user_id, weekly_summary, alert_notifications, goal_notifications)
            VALUES (%s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                weekly_summary = VALUES(weekly_summary),
                alert_notifications = VALUES(alert_notifications),
                goal_notifications = VALUES(goal_notifications),
                updated_at = CURRENT_TIMESTAMP
            """,
            (user_id, weekly_summary, alert_notifications, goal_notifications),
        )
        commit()
    finally:
        cursor.close()


def upsert_privacy(user_id: int | str, is_public: int) -> None:
    cursor = create_cursor()
    try:
        cursor.execute(
            """
            INSERT INTO user_preferences (user_id, is_public)
            VALUES (%s, %s)
            ON DUPLICATE KEY UPDATE
                is_public = VALUES(is_public),
                updated_at = CURRENT_TIMESTAMP
            """,
            (user_id, is_public),
        )
        commit()
    finally:
        cursor.close()


def create_support_ticket(user_id: int | str, subject: str, message: str) -> None:
    cursor = create_cursor()
    try:
        cursor.execute(
            "INSERT INTO support_tickets (user_id, subject, message) VALUES (%s, %s, %s)",
            (user_id, subject, message),
        )
        commit()
    finally:
        cursor.close()


def fetch_activity_rows(user_id: int | str):
    cursor = create_cursor()
    try:
        cursor.execute(
            """
            SELECT id, category, co2_kg, activity_date, notes, created_at
            FROM user_activity
            WHERE user_id = %s
            ORDER BY created_at DESC
            """,
            (user_id,),
        )
        return cursor.fetchall() or []
    finally:
        cursor.close()


def clear_activity_rows(user_id: int | str) -> None:
    cursor = create_cursor()
    try:
        cursor.execute("DELETE FROM user_activity WHERE user_id = %s", (user_id,))
        commit()
    finally:
        cursor.close()


def delete_account_everything(user_id: int | str) -> None:
    cursor = create_cursor()
    try:
        cursor.execute("DELETE FROM support_tickets WHERE user_id = %s", (user_id,))
        cursor.execute("DELETE FROM user_notifications WHERE user_id = %s", (user_id,))
        cursor.execute("DELETE FROM user_preferences WHERE user_id = %s", (user_id,))
        cursor.execute("DELETE FROM user_activity WHERE user_id = %s", (user_id,))
        cursor.execute("DELETE FROM users WHERE id = %s", (user_id,))
        commit()
    finally:
        cursor.close()
