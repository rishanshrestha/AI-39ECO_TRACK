"""Data-access helpers for authentication and account flows."""
from __future__ import annotations

from typing import Any

from pymysql.err import IntegrityError

from app.extensions import mysql


def create_cursor():
    return mysql.connection.cursor()


def commit() -> None:
    mysql.connection.commit()


def rollback() -> None:
    mysql.connection.rollback()


def fetch_user_by_id(user_id: int | str) -> dict[str, Any] | None:
    cursor = create_cursor()
    try:
        cursor.execute(
            "SELECT id, name, display_name, email, username, avatar_url FROM users WHERE id = %s LIMIT 1",
            (user_id,),
        )
        return cursor.fetchone()
    finally:
        cursor.close()


def fetch_user_by_email(email: str) -> dict[str, Any] | None:
    cursor = create_cursor()
    try:
        cursor.execute(
            "SELECT id, name, display_name, email, username, avatar_url, password FROM users WHERE email = %s",
            (email,),
        )
        return cursor.fetchone()
    finally:
        cursor.close()


def email_exists(email: str) -> bool:
    cursor = create_cursor()
    try:
        cursor.execute("SELECT id FROM users WHERE email = %s", (email,))
        return cursor.fetchone() is not None
    finally:
        cursor.close()


def create_local_user(name: str, email: str, password_hash: str) -> int:
    cursor = create_cursor()
    try:
        cursor.execute(
            """
            INSERT INTO users (name, email, password)
            VALUES (%s, %s, %s)
            """,
            (name, email, password_hash),
        )
        user_id = cursor.lastrowid
        commit()
        return user_id
    finally:
        cursor.close()


def fetch_user_by_email_or_google_id(email: str, google_id: str | None) -> dict[str, Any] | None:
    cursor = create_cursor()
    try:
        if google_id:
            cursor.execute(
                """
                SELECT id, name, email, username, avatar_url, google_id, oauth_provider
                FROM users
                WHERE google_id = %s OR email = %s
                LIMIT 1
                """,
                (google_id, email),
            )
        else:
            cursor.execute(
                """
                SELECT id, name, email, username, avatar_url, google_id, oauth_provider
                FROM users
                WHERE email = %s
                LIMIT 1
                """,
                (email,),
            )
        return cursor.fetchone()
    finally:
        cursor.close()


def sync_existing_google_user(user: dict[str, Any], google_profile: dict[str, Any]) -> dict[str, Any]:
    cursor = create_cursor()
    try:
        updates = []
        params: list[Any] = []

        if google_profile["google_id"] and not user.get("google_id"):
            updates.append("google_id = %s")
            params.append(google_profile["google_id"])

        if user.get("oauth_provider") != "google":
            updates.append("oauth_provider = %s")
            params.append("google")

        current_name = (user.get("name") or "").strip()
        if google_profile["name"] and (not current_name or current_name == "Google User"):
            updates.append("name = %s")
            params.append(google_profile["name"])

        if google_profile["avatar_url"] and google_profile["avatar_url"] != user.get("avatar_url"):
            updates.append("avatar_url = %s")
            params.append(google_profile["avatar_url"])

        if updates:
            params.append(user["id"])
            cursor.execute(f"UPDATE users SET {', '.join(updates)} WHERE id = %s", tuple(params))
            commit()

        merged_user = dict(user)
        merged_user.update(
            {
                "name": google_profile["name"] or user.get("name") or "Google User",
                "google_id": google_profile["google_id"] or user.get("google_id"),
                "oauth_provider": "google",
                "avatar_url": google_profile["avatar_url"] or user.get("avatar_url"),
            }
        )
        return merged_user
    finally:
        cursor.close()


def create_google_user(google_profile: dict[str, Any], generated_password_hash: str) -> dict[str, Any]:
    cursor = create_cursor()
    try:
        cursor.execute(
            """
            INSERT INTO users (name, email, password, google_id, oauth_provider, avatar_url)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                google_profile["name"],
                google_profile["email"],
                generated_password_hash,
                google_profile["google_id"],
                "google",
                google_profile["avatar_url"],
            ),
        )
        created_user = {
            "id": cursor.lastrowid,
            "name": google_profile["name"],
            "email": google_profile["email"],
            "google_id": google_profile["google_id"],
            "oauth_provider": "google",
            "avatar_url": google_profile["avatar_url"],
        }
        commit()
        return created_user
    finally:
        cursor.close()


def upsert_google_user(google_profile: dict[str, Any], generated_password_hash: str) -> dict[str, Any]:
    try:
        user = fetch_user_by_email_or_google_id(google_profile["email"], google_profile["google_id"])
        if user:
            return sync_existing_google_user(user, google_profile)
        return create_google_user(google_profile, generated_password_hash)
    except IntegrityError:
        rollback()
        user = fetch_user_by_email_or_google_id(google_profile["email"], None)
        if not user:
            raise
        return sync_existing_google_user(user, google_profile)


def update_user_password(user_id: int, password_hash: str) -> None:
    cursor = create_cursor()
    try:
        cursor.execute("UPDATE users SET password = %s WHERE id = %s", (password_hash, user_id))
        commit()
    finally:
        cursor.close()
