# backend/db_manager.py
"""
Pure MongoDB Atlas database management module for LearningAI.
All data persistence (Users, Notes, Quizzes, Subjects, Roadmaps, Chat History)
is handled exclusively via MongoDB using pymongo.
"""

import os
from datetime import datetime
from typing import Optional, Dict, Any, List
from pymongo import MongoClient, ASCENDING, DESCENDING
from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError
from bson.objectid import ObjectId

try:
    import mongomock
except ImportError:
    mongomock = None

_mongo_client: Optional[Any] = None
_mongo_db: Optional[Any] = None
_is_mock: bool = False
_db_status_message: str = "Uninitialized"


def _to_object_id(id_val: Any) -> Optional[ObjectId]:
    """Safely convert string or ObjectId into ObjectId."""
    if isinstance(id_val, ObjectId):
        return id_val
    try:
        return ObjectId(str(id_val))
    except Exception:
        return None


def init_db(uri: Optional[str] = None) -> str:
    """
    Initializes the MongoDB connection and ensures collections and indexes.
    Uses MONGODB_URI environment variable or explicit uri.
    """
    global _mongo_client, _mongo_db, _is_mock, _db_status_message

    target_uri = (uri or os.environ.get("MONGODB_URI", "")).strip()
    db_name = os.environ.get("MONGODB_DB_NAME", "learningai").strip()

    if target_uri:
        try:
            client = MongoClient(target_uri, serverSelectionTimeoutMS=5000)
            client.admin.command("ping")
            _mongo_client = client
            _mongo_db = client[db_name]
            _is_mock = False
            _db_status_message = f"Connected to MongoDB Atlas (database: {db_name})"
            print(f"[DB] [OK] {_db_status_message}")
        except Exception as e:
            print(f"[DB] [ERROR] MongoDB Atlas connection error: {e}")
            if mongomock:
                print("[DB] [WARN] Falling back to in-memory MongoDB mock for development.")
                _mongo_client = mongomock.MongoClient()
                _mongo_db = _mongo_client[db_name]
                _is_mock = True
                _db_status_message = f"Connected to in-memory MongoDB mock ({type(e).__name__})"
            else:
                raise ConnectionError(f"Could not connect to MongoDB Atlas: {e}")
    else:
        if mongomock:
            print("[DB] [INFO] MONGODB_URI not set. Using in-memory MongoDB mock.")
            _mongo_client = mongomock.MongoClient()
            _mongo_db = _mongo_client[db_name]
            _is_mock = True
            _db_status_message = "Using in-memory MongoDB mock (MONGODB_URI not set)"
        else:
            raise ValueError("MONGODB_URI is required. Please set MONGODB_URI in backend/.env")

    # Ensure required indexes
    _mongo_db.users.create_index([("email", ASCENDING)], unique=True)
    _mongo_db.subjects.create_index(
        [("branch", ASCENDING), ("semester", ASCENDING), ("name", ASCENDING)],
        unique=True
    )
    _mongo_db.roadmaps.create_index([("branch", ASCENDING)], unique=True)
    _mongo_db.notes.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)])
    _mongo_db.quizzes.create_index([("user_id", ASCENDING), ("attempted_at", DESCENDING)])
    _mongo_db.chat_history.create_index([("user_id", ASCENDING), ("created_at", ASCENDING)])

    return "mongodb"


def get_db():
    """Get the active MongoDB database object."""
    global _mongo_db
    if _mongo_db is None:
        init_db()
    return _mongo_db


def get_db_status() -> Dict[str, Any]:
    """Returns database status for the /health check."""
    return {
        "engine": "mongodb",
        "status": _db_status_message,
        "is_mock": _is_mock,
        "configured": bool(os.environ.get("MONGODB_URI"))
    }


# ===========================================================================
# Users Collection Operations
# ===========================================================================

def create_user(name: str, email: str, password_hash: str, branch: str, semester: int) -> Optional[str]:
    """Create a new user. Returns string ID or None if duplicate email."""
    db = get_db()
    norm_email = email.strip().lower()
    doc = {
        "name": name.strip(),
        "email": norm_email,
        "password_hash": password_hash,
        "branch": branch.strip(),
        "semester": int(semester),
        "created_at": datetime.utcnow()
    }
    try:
        res = db.users.insert_one(doc)
        return str(res.inserted_id)
    except Exception as e:
        print(f"[DB Error] create_user: {e}")
        return None


def _serialize_doc(doc: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Ensure _id and id are JSON-serializable strings."""
    if not doc:
        return None
    if "_id" in doc:
        doc["id"] = str(doc["_id"])
        doc["_id"] = str(doc["_id"])
    return doc


def get_user_by_email(email: str) -> Optional[Dict[str, Any]]:
    """Retrieve user record by email."""
    db = get_db()
    u = db.users.find_one({"email": email.strip().lower()})
    return _serialize_doc(u)


def get_user_by_id(user_id: Any) -> Optional[Dict[str, Any]]:
    """Retrieve user record by ID."""
    db = get_db()
    oid = _to_object_id(user_id)
    query = {"_id": oid} if oid else {"_id": str(user_id)}
    u = db.users.find_one(query)
    return _serialize_doc(u)


def update_user_profile(user_id: Any, branch: str, semester: int) -> bool:
    """Update user's branch and semester."""
    db = get_db()
    oid = _to_object_id(user_id)
    query = {"_id": oid} if oid else {"_id": str(user_id)}
    res = db.users.update_one(
        query,
        {"$set": {"branch": branch.strip(), "semester": int(semester)}}
    )
    return res.modified_count > 0 or res.matched_count > 0


def get_user_info(user_id: Any) -> Dict[str, Any]:
    """Helper for recommender: returns name, branch, semester."""
    user = get_user_by_id(user_id)
    if not user:
        return {}
    return {
        "name": user.get("name", "Student"),
        "branch": user.get("branch", "Engineering"),
        "semester": user.get("semester", 1)
    }


# ===========================================================================
# Notes Collection Operations (CRUD)
# ===========================================================================

def create_note(user_id: Any, title: str, subject: str, content: str, tags: str = "") -> Optional[str]:
    """Create a new study note for a student."""
    db = get_db()
    doc = {
        "user_id": str(user_id),
        "title": title.strip(),
        "subject": subject.strip(),
        "content": content.strip(),
        "tags": tags.strip(),
        "created_at": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"),
        "updated_at": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    }
    try:
        res = db.notes.insert_one(doc)
        return str(res.inserted_id)
    except Exception as e:
        print(f"[DB Error] create_note: {e}")
        return None


def get_notes_for_user(user_id: Any, search: Optional[str] = None, subject: Optional[str] = None) -> List[Dict[str, Any]]:
    """Retrieve all study notes for a student with search & filter support."""
    db = get_db()
    query: Dict[str, Any] = {"user_id": str(user_id)}
    if subject:
        query["subject"] = subject
    if search:
        query["$or"] = [
            {"title": {"$regex": search, "$options": "i"}},
            {"content": {"$regex": search, "$options": "i"}},
            {"tags": {"$regex": search, "$options": "i"}}
        ]
    cursor = db.notes.find(query).sort("created_at", DESCENDING)
    return [_serialize_doc(doc) for doc in cursor]


def get_note_by_id(note_id: Any, user_id: Any) -> Optional[Dict[str, Any]]:
    """Retrieve a single note verified by owner user_id."""
    db = get_db()
    oid = _to_object_id(note_id)
    query = {"_id": oid, "user_id": str(user_id)} if oid else {"_id": str(note_id), "user_id": str(user_id)}
    doc = db.notes.find_one(query)
    return _serialize_doc(doc)


def update_note(note_id: Any, user_id: Any, title: str, subject: str, content: str, tags: str = "") -> bool:
    """Update an existing note."""
    db = get_db()
    oid = _to_object_id(note_id)
    query = {"_id": oid, "user_id": str(user_id)} if oid else {"_id": str(note_id), "user_id": str(user_id)}
    res = db.notes.update_one(
        query,
        {"$set": {
            "title": title.strip(),
            "subject": subject.strip(),
            "content": content.strip(),
            "tags": tags.strip(),
            "updated_at": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
        }}
    )
    return res.modified_count > 0 or res.matched_count > 0


def delete_note(note_id: Any, user_id: Any) -> bool:
    """Delete a note."""
    db = get_db()
    oid = _to_object_id(note_id)
    query = {"_id": oid, "user_id": str(user_id)} if oid else {"_id": str(note_id), "user_id": str(user_id)}
    res = db.notes.delete_one(query)
    return res.deleted_count > 0


# ===========================================================================
# Quizzes Collection Operations
# ===========================================================================

def save_quiz_result(user_id: Any, subject_id: Any, score: int) -> Optional[str]:
    """Store student quiz score."""
    db = get_db()
    doc = {
        "user_id": str(user_id),
        "subject_id": str(subject_id),
        "score": int(score),
        "attempted_at": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    }
    try:
        res = db.quizzes.insert_one(doc)
        return str(res.inserted_id)
    except Exception as e:
        print(f"[DB Error] save_quiz_result: {e}")
        return None


def get_user_quiz_results(user_id: Any) -> List[Dict[str, Any]]:
    """Retrieve quiz results for user with resolved subject names."""
    db = get_db()
    quizzes = list(db.quizzes.find({"user_id": str(user_id)}).sort("attempted_at", DESCENDING))
    results = []
    for q in quizzes:
        sub_id = q.get("subject_id")
        sub_name = "Subject Quiz"
        if sub_id:
            sub = get_subject_by_id(sub_id)
            if sub:
                sub_name = sub.get("name", sub_name)
        results.append({
            "id": str(q["_id"]),
            "subject_id": sub_id,
            "subject_name": sub_name,
            "score": q.get("score", 0),
            "attempted_at": q.get("attempted_at", "")
        })
    return results


def get_user_scores(user_id: Any) -> List[Dict[str, Any]]:
    """Helper for recommender: returns list of {subject_id, subject_name, score}."""
    return get_user_quiz_results(user_id)


# ===========================================================================
# Subjects Collection Operations
# ===========================================================================

def get_subjects_by_branch_sem(branch: str, semester: int) -> List[Dict[str, Any]]:
    """Retrieve cached subjects for a branch and semester."""
    db = get_db()
    cursor = db.subjects.find({"branch": branch, "semester": int(semester)})
    return [_serialize_doc(s) for s in cursor]


def save_subjects_batch(branch: str, semester: int, subjects_list: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Cache generated subjects in MongoDB and return subjects with string IDs."""
    db = get_db()
    for item in subjects_list:
        doc = {
            "name": item["name"],
            "branch": branch,
            "semester": int(semester),
            "roadmap": item.get("roadmap", []),
            "created_at": datetime.utcnow()
        }
        try:
            db.subjects.find_one_and_update(
                {"branch": branch, "semester": int(semester), "name": item["name"]},
                {"$setOnInsert": doc},
                upsert=True,
                return_document=True
            )
        except Exception:
            pass

    return get_subjects_by_branch_sem(branch, semester)


def delete_subjects_by_branch_sem(branch: str, semester: int) -> None:
    """Clear subjects for regeneration."""
    db = get_db()
    db.subjects.delete_many({"branch": branch, "semester": int(semester)})


def get_subject_by_id(subject_id: Any) -> Optional[Dict[str, Any]]:
    """Retrieve a subject by ID."""
    db = get_db()
    oid = _to_object_id(subject_id)
    query = {"_id": oid} if oid else {"_id": str(subject_id)}
    s = db.subjects.find_one(query)
    return _serialize_doc(s)


def get_subject_by_name(name: str, branch: str, semester: int) -> Optional[Dict[str, Any]]:
    """Retrieve a subject by name, branch, and semester."""
    db = get_db()
    s = db.subjects.find_one({"name": name, "branch": branch, "semester": int(semester)})
    return _serialize_doc(s)


# ===========================================================================
# Roadmaps Collection Operations
# ===========================================================================

def get_roadmap_by_branch(branch: str) -> Optional[List[str]]:
    """Retrieve cached career roadmap for branch."""
    db = get_db()
    r = db.roadmaps.find_one({"branch": branch})
    if r and "roadmap" in r:
        return r["roadmap"]
    return None


def save_roadmap_by_branch(branch: str, roadmap: List[str]) -> None:
    """Save career roadmap for branch."""
    db = get_db()
    db.roadmaps.update_one(
        {"branch": branch},
        {"$set": {"branch": branch, "roadmap": roadmap, "updated_at": datetime.utcnow()}},
        upsert=True
    )


# ===========================================================================
# Chat History Operations (LearnBot)
# ===========================================================================

def save_chat_turn(user_id: Any, role: str, content: str) -> None:
    """Persist student conversation turn."""
    db = get_db()
    try:
        db.chat_history.insert_one({
            "user_id": str(user_id),
            "role": role,
            "content": content,
            "created_at": datetime.utcnow()
        })
    except Exception as e:
        print(f"[DB Error] save_chat_turn: {e}")


def get_recent_chat(user_id: Any, limit: int = 20) -> List[Dict[str, str]]:
    """Retrieve recent chat turns."""
    db = get_db()
    try:
        turns = list(db.chat_history.find({"user_id": str(user_id)}).sort("created_at", ASCENDING).limit(limit))
        return [{"role": t.get("role", "user"), "content": t.get("content", "")} for t in turns]
    except Exception:
        return []
