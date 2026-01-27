"""WSGI entry point for production deployment."""

import os
from app import app

# Initialize database if not exists
DB_PATH = os.path.join(os.path.dirname(__file__), "learning_ai.db")
if not os.path.exists(DB_PATH):
    from db_init import init_db
    init_db()

if __name__ == "__main__":
    app.run()
