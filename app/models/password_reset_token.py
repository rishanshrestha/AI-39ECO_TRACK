"""Data-access helpers for password reset tokens."""
from __future__ import annotations

from typing import Any

from app.extensions import mysql


def _cursor():
    return mysql.connection.cursor()


def _commit() -> None:
    mysql.connection.commit()


def ensure_table() -> None:
    cursor = _cursor()
    try:
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS password_reset_tokens (
                id INT AUTO_INCREMENT PRIMARY KEY,
                user_id INT NOT NULL,
                token_hash CHAR(64) NOT NULL,
                expires_at DATETIME NOT NULL,
                used_at DATETIME NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                INDEX idx_prt_user_id (user_id),
                INDEX idx_prt_token_hash (token_hash),
                INDEX idx_prt_expires_at (expires_at),
                CONSTRAINT fk_prt_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )
        _commit()
    finally:
        cursor.close()


def delete_for_user(user_id: int) -> None:
    cursor = _cursor()
    try:
        cursor.execute("DELETE FROM password_reset_tokens WHERE user_id = %s", (user_id,))
        _commit()
    finally:
        cursor.close()


def create(user_id: int, token_hash: str, expires_at) -> None:
    cursor = _cursor()
    try:
        cursor.execute(
            """
            INSERT INTO password_reset_tokens (user_id, token_hash, expires_at, used_at)
            VALUES (%s, %s, %s, NULL)
            """,
            (user_id, token_hash, expires_at),
        )
        _commit()
    finally:
        cursor.close()


def find_by_hash(token_hash: str) -> dict[str, Any] | None:
    cursor = _cursor()
    try:
        cursor.execute(
            """
            SELECT id, user_id, expires_at, used_at
            FROM password_reset_tokens
            WHERE token_hash = %s
            LIMIT 1
            """,
            (token_hash,),
        )
        return cursor.fetchone()
    finally:
        cursor.close()


def mark_used_by_hash(token_hash: str, used_at) -> None:
    cursor = _cursor()
    try:
        cursor.execute("UPDATE password_reset_tokens SET used_at = %s WHERE token_hash = %s", (used_at, token_hash))
        _commit()
    finally:
        cursor.close()


def invalidate_active_for_user(user_id: int) -> None:
    cursor = _cursor()
    try:
        cursor.execute(
            """
            UPDATE password_reset_tokens
            SET used_at = UTC_TIMESTAMP()
            WHERE user_id = %s AND used_at IS NULL
            """,
            (user_id,),
        )
        _commit()
    finally:
        cursor.close()


def create_with_ttl_minutes(user_id: int, token_hash: str, ttl_minutes: int) -> None:
    cursor = _cursor()
    try:
        cursor.execute(
            """
            INSERT INTO password_reset_tokens (user_id, token_hash, expires_at)
            VALUES (%s, %s, DATE_ADD(UTC_TIMESTAMP(), INTERVAL %s MINUTE))
            """,
            (user_id, token_hash, ttl_minutes),
        )
        _commit()
    finally:
        cursor.close()


def find_valid_by_hash(token_hash: str) -> dict[str, Any] | None:
    cursor = _cursor()
    try:
        cursor.execute(
            """
            SELECT id, user_id
            FROM password_reset_tokens
            WHERE token_hash = %s
              AND used_at IS NULL
              AND expires_at > UTC_TIMESTAMP()
            LIMIT 1
            """,
            (token_hash,),
        )
        return cursor.fetchone()
    finally:
        cursor.close()


def mark_used_by_id(token_id: int) -> None:
    cursor = _cursor()
    try:
        cursor.execute("UPDATE password_reset_tokens SET used_at = UTC_TIMESTAMP() WHERE id = %s", (token_id,))
        _commit()
    finally:
        cursor.close()
