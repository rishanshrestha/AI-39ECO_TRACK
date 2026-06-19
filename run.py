import os

from app import create_app
from app.models.industry_emission import ensure_industry_schema

app = create_app()

with app.app_context():
    ensure_industry_schema()


if __name__ == "__main__":
    debug_mode = os.getenv("FLASK_DEBUG", "0") == "1"
    app.run(
        debug=True,
        use_reloader=debug_mode,
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "5000")),
    )





