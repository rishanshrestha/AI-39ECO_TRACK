from app.utils.db import get_db

class ElectricityModel:

    @staticmethod
    def add_electricity_entry(user_id, electricity_type, consumption, emission):

        db = get_db()
        cursor = db.cursor()

        sql = """
        INSERT INTO electricity_entries
        (user_id, electricity_type, consumption, emission)
        VALUES(%s,%s,%s,%s)
        """

        values = (
            user_id,
            electricity_type,
            consumption,
            emission
        )

        cursor.execute(sql, values)

        db.commit()

        return True