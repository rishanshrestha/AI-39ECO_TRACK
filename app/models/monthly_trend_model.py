from app.utils.db import get_db

class MonthlyTrendModel:
    
    @staticmethod
    def get_monthly_trends(user_id):
        db = get_db()
        cursor = db.cursor()

        sql = """
        SELECT MONTH(entry_date) AS month, SUM(emission) AS total_emission
        FROM transport_entries
        FROM  electricity_entries
        FROM food_entries
        WHERE user_id = %s
        GROUP BY MONTH(entry_date)
        ORDER BY MONTH(entry_date)
        """

        cursor.execute(sql, (user_id,))
        results = cursor.fetchall()

        trends = []
        for row in results:
            trends.append({
                "month": row[0],
                "total_emission": row[1]
            })

        return trends