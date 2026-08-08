import os
import datetime
from dotenv import load_dotenv
import streamlit as st
from pymongo import MongoClient

load_dotenv()

_client = None


def get_mongo_uri() -> str:
    uri = None
    if hasattr(st, "secrets"):
        try:
            uri = st.secrets["MONGODB_URI"]
        except (KeyError, TypeError):
            uri = None

    if not uri:
        uri = os.getenv("MONGODB_URI")

    if not uri:
        raise RuntimeError("MONGODB_URI must be set in Streamlit secrets or environment")

    return uri


def get_client() -> MongoClient:
    global _client
    if _client is None:
        _client = MongoClient(get_mongo_uri(), serverSelectionTimeoutMS=5000)
    return _client


def get_database():
    db_name = os.getenv("MONGODB_DB", "chat2site")
    return get_client()[db_name]


def get_collection():
    collection_name = os.getenv("MONGODB_COLLECTION", "conversations")
    return get_database()[collection_name]


def create_session(session_id: str, metadata: dict | None = None) -> None:
    if metadata is None:
        metadata = {}
    now = datetime.datetime.utcnow()
    session_doc = {
        "session_id": session_id,
        "created_at": now,
        "updated_at": now,
        "metadata": metadata,
        "conversation": [],
    }
    get_collection().insert_one(session_doc)


def save_message(session_id: str, role: str, content: str, timestamp: datetime.datetime | None = None) -> None:
    if timestamp is None:
        timestamp = datetime.datetime.utcnow()
    message = {
        "role": role,
        "content": content,
        "timestamp": timestamp,
    }
    get_collection().update_one(
        {"session_id": session_id},
        {"$push": {"conversation": message}, "$set": {"updated_at": timestamp}},
        upsert=False,
    )
