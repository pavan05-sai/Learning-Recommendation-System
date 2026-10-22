# backend/db_init.py
"""
MongoDB Atlas Schema & Index Initialization for LearningAI.
Ensures required collections and indexes exist in MongoDB Atlas.
"""

import os
from pymongo import MongoClient, ASCENDING, DESCENDING

try:
    import mongomock
except ImportError:
    mongomock = None


def get_mongo_client(uri: str | None = None):
    """Obtain a connected MongoClient instance."""
    uri = uri or os.environ.get("MONGODB_URI", "").strip()
    if uri:
        client = MongoClient(uri, serverSelectionTimeoutMS=5000)
        client.admin.command("ping")
        return client, False
    elif mongomock:
        print("[DB Init] [INFO] No MONGODB_URI set; using in-memory mock client.")
        return mongomock.MongoClient(), True
    else:
        raise ValueError("MONGODB_URI is required. Please set MONGODB_URI in backend/.env")


def init_db(uri: str | None = None) -> None:
    """Create all required collections and indexes in MongoDB."""
    client, is_mock = get_mongo_client(uri)
    db_name = os.environ.get("MONGODB_DB_NAME", "learningai")
    db = client[db_name]

    # Users: unique index on lowercase email
    db.users.create_index([("email", ASCENDING)], unique=True)

    # Subjects: unique compound index on branch + semester + subject name
    db.subjects.create_index(
        [("branch", ASCENDING), ("semester", ASCENDING), ("name", ASCENDING)],
        unique=True
    )

    # Roadmaps: unique index on branch
    db.roadmaps.create_index([("branch", ASCENDING)], unique=True)

    # Notes: index on student user_id and creation date
    db.notes.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)])

    # Quizzes: index on user_id and attempt date
    db.quizzes.create_index([("user_id", ASCENDING), ("attempted_at", DESCENDING)])

    # Chat history: index on user_id and timestamp
    db.chat_history.create_index([("user_id", ASCENDING), ("created_at", ASCENDING)])

    cluster_info = "Mock Database" if is_mock else f"Atlas Database: '{db_name}'"
    print(f"[DB Init] [OK] MongoDB indexes initialized successfully on {cluster_info}.")


if __name__ == "__main__":
    init_db()
