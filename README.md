# EcoTrack AI

## Getting Started

1. Clone the repo
2. Copy `.env.example` to `.env` and fill in your DB credentials
3. Create the database: `CREATE DATABASE IF NOT EXISTS ecotrack_ai;`
4. Run: `python scripts/setup.py`
5. Run: `python run.py`

EcoTrack AI is a Flask + MySQL carbon tracking app. The schema is now bootstrapped through the SQL files in `scripts/`, and the app will warn you at startup if the database is missing critical tables.
