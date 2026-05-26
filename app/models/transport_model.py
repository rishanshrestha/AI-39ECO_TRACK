from app.utils.db import get_db
from datetime import datetime


class TransportModel:

    @staticmethod
    def add_transport(user_id, transport_type, distance, emission):

        db = get_db()
        cursor = db.cursor()

        sql = """
        INSERT INTO transport_entries
        (user_id, transport_type, distance, emission, created_at)
        VALUES (%s, %s, %s, %s, %s)
        """

        values = (
            user_id,
            transport_type,
            distance,
            emission,
            datetime.now()
        )

        cursor.execute(sql, values)
        db.commit()

        cursor.close()
        db.close()

        return True