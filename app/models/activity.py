from app.utils.db import get_db

class ActivityModel:

    @staticmethod
    def add_activity(user_id, activity_type, description, emission):

        db = get_db()
        cursor = db.cursor()

        sql = """
        INSERT INTO activities
        (user_id, activity_type, description, emission)
        VALUES(%s,%s,%s,%s)
        """

        values = (
            user_id,
            activity_type,
            description,
            emission
        )

        cursor.execute(sql, values)

        db.commit()

        return True