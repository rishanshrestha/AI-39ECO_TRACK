from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import create_app
from app.extensions import mysql
from app.models.monthly_trends import sync_emission_logs_for_date


def main() -> None:
    app = create_app()
    synced = 0

    with app.app_context():
        cursor = mysql.connection.cursor()
        try:
            cursor.execute(
                """
                SELECT DISTINCT user_id, date AS log_date
                FROM transport_logs
                WHERE date IS NOT NULL
                """
            )
            transport_pairs = {(int(row["user_id"]), row["log_date"]) for row in (cursor.fetchall() or [])}

            cursor.execute(
                """
                SELECT DISTINCT user_id, activity_date AS log_date
                FROM user_activity
                WHERE activity_date IS NOT NULL
                """
            )
            activity_pairs = {(int(row["user_id"]), row["log_date"]) for row in (cursor.fetchall() or [])}
        finally:
            cursor.close()

        all_pairs = sorted(transport_pairs | activity_pairs, key=lambda x: (x[0], x[1]))

        for user_id, log_date in all_pairs:
            sync_emission_logs_for_date(user_id, log_date)
            synced += 1
            print(f"Synced user_id={user_id} date={log_date}")

    print(f"Backfill complete. {synced} dates synced.")


if __name__ == "__main__":
    main()
