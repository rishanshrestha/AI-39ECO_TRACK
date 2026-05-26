from app.utils.db import get_db


class UserModel:

    @staticmethod
    def create_user(username, email, password):

        db = get_db()
        cursor = db.cursor()

        sql = """
        INSERT INTO users(username, email, password)
        VALUES(%s,%s,%s)
        """

        values = (username, email, password)

        cursor.execute(sql, values)

        db.commit()

        return cursor.lastrowid