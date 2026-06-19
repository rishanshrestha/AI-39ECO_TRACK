import os
from pathlib import Path

import mysql.connector
from dotenv import load_dotenv


def _load_env() -> None:
    project_root = Path(__file__).resolve()
    for parent in project_root.parents:
        if (parent / ".env").exists():
            load_dotenv(parent / ".env", override=False)
            return


def get_db_connection():
    _load_env()
    return mysql.connector.connect(
        host=os.getenv("MYSQL_HOST", "localhost"),
        user=os.getenv("MYSQL_USER", "root"),
        password=os.getenv("MYSQL_PASSWORD", "benod206"),
        database=os.getenv("MYSQL_DB", "ecotrack_ai"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
    )
