from app.utils.db import get_db

class FoodModel:

    @staticmethod
    def add_food_entry(user_id, food_type, quantity, emission):

        db = get_db()
        cursor = db.cursor()

        sql = """
        INSERT INTO food_entries
        (user_id, food_type, quantity, emission)
        VALUES(%s,%s,%s,%s)
        """

        values = (
            user_id,
            food_type,
            quantity,
            emission
        )

        cursor.execute(sql, values)

        db.commit()

        return True