from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import mysql.connector
from dotenv import load_dotenv


def _split_sql_statements(sql_text: str) -> list[str]:
    statements: list[str] = []
    buffer: list[str] = []
    in_single = False
    in_double = False
    in_backtick = False
    in_line_comment = False
    in_block_comment = False
    i = 0

    while i < len(sql_text):
        ch = sql_text[i]
        nxt = sql_text[i + 1] if i + 1 < len(sql_text) else ""

        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
                buffer.append(ch)
            i += 1
            continue

        if in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 2
                continue
            i += 1
            continue

        if not in_single and not in_double and not in_backtick:
            if ch == "-" and nxt == "-" and (i + 2 >= len(sql_text) or sql_text[i + 2].isspace()):
                in_line_comment = True
                i += 2
                continue
            if ch == "#":
                in_line_comment = True
                i += 1
                continue
            if ch == "/" and nxt == "*":
                in_block_comment = True
                i += 2
                continue

        if ch == "'" and not in_double and not in_backtick:
            if in_single and nxt == "'":
                buffer.append(ch)
                buffer.append(nxt)
                i += 2
                continue
            in_single = not in_single
        elif ch == '"' and not in_single and not in_backtick:
            in_double = not in_double
        elif ch == "`" and not in_single and not in_double:
            in_backtick = not in_backtick

        if ch == ";" and not in_single and not in_double and not in_backtick:
            statement = "".join(buffer).strip()
            if statement:
                statements.append(statement)
            buffer = []
        else:
            buffer.append(ch)
        i += 1

    tail = "".join(buffer).strip()
    if tail:
        statements.append(tail)
    return statements


def _load_db_config(project_root: Path) -> dict[str, str]:
    env_path = project_root / ".env"
    load_dotenv(env_path, override=False)
    return {
        "host": os.getenv("MYSQL_HOST", "localhost"),
        "user": os.getenv("MYSQL_USER", "root"),
        "password": os.getenv("MYSQL_PASSWORD", ""),
        "database": os.getenv("MYSQL_DB", "ecotrack_ai"),
        "port": int(os.getenv("MYSQL_PORT", "3306")),
    }


def _run_sql_file(cursor, connection, sql_path: Path) -> bool:
    print(f"Running {sql_path.name}...")
    statements = _split_sql_statements(sql_path.read_text(encoding="utf-8"))
    had_error = False

    for index, statement in enumerate(statements, start=1):
        try:
            cursor.execute(statement)
            connection.commit()
            print(f"  [OK] Statement {index}")
        except mysql.connector.Error as exc:
            connection.rollback()
            had_error = True
            print(f"  [ERROR] Statement {index}: {exc}")

    return not had_error


def _run_python_seed(script_path: Path) -> bool:
    if not script_path.exists():
        return True

    print(f"Running {script_path.name}...")
    result = subprocess.run([sys.executable, str(script_path)], check=False)
    if result.returncode == 0:
        print("  [OK] Seed script completed")
        return True

    print(f"  [ERROR] Seed script exited with code {result.returncode}")
    return False


def main() -> int:
    project_root = Path(__file__).resolve().parents[1]
    sql_dir = project_root / "scripts"
    env = _load_db_config(project_root)

    try:
        connection = mysql.connector.connect(**env)
    except mysql.connector.Error as exc:
        print(f"Unable to connect to MySQL: {exc}")
        print("Make sure the database exists and your .env credentials are correct.")
        return 1

    try:
        cursor = connection.cursor()
        try:
            migrate_ok = _run_sql_file(cursor, connection, sql_dir / "migrate.sql")
            seed_ok = _run_sql_file(cursor, connection, sql_dir / "seed_dev_data.sql")
            demo_seed_ok = _run_python_seed(sql_dir / "seed_monthly_trends_demo.py")
            if migrate_ok and seed_ok and demo_seed_ok:
                print("Setup completed successfully.")
                return 0
            print("Setup completed with errors. Review the messages above.")
            return 1
        finally:
            cursor.close()
    finally:
        connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
