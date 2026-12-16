import os
import datetime
import uuid
from dotenv import load_dotenv
import streamlit as st
from pymongo import MongoClient, DESCENDING
from pymongo.errors import DuplicateKeyError

load_dotenv()

_client = None
_google_sub_index_ready = False


# ---------------------------------------------------------------------------
# Connection helpers
# ---------------------------------------------------------------------------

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


# ---------------------------------------------------------------------------
# Legacy – conversations collection
# ---------------------------------------------------------------------------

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
        "ground_truth": {},
    }
    get_collection().insert_one(session_doc)


def save_ground_truth(session_id: str, ground_truth: dict | None, timestamp: datetime.datetime | None = None) -> None:
    if timestamp is None:
        timestamp = datetime.datetime.utcnow()
    payload = ground_truth or {}
    get_collection().update_one(
        {"session_id": session_id},
        {"$set": {"ground_truth": payload, "updated_at": timestamp}},
        upsert=False,
    )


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


# ---------------------------------------------------------------------------
# Users collection
# ---------------------------------------------------------------------------

def _users():
    return get_database()["users"]


def get_user_by_phone(phone_number: str) -> dict | None:
    """Return the user document for a given phone number, or None."""
    return _users().find_one({"phone_number": phone_number})


def create_user(phone_number: str) -> dict:
    """Create a new user record and return it."""
    now = datetime.datetime.utcnow()
    doc = {
        "user_id": str(uuid.uuid4()),
        "phone_number": phone_number,
        "created_at": now,
        "last_login_at": now,
        "status": "active",
        "first_project_id": None,
    }
    _users().insert_one(doc)
    return doc


def get_or_create_user(phone_number: str) -> dict:
    """Fetch existing user or create one if they don't exist."""
    user = get_user_by_phone(phone_number)
    if user is None:
        user = create_user(phone_number)
    return user


def get_or_create_google_user(google_sub: str, email: str | None, display_name: str | None) -> dict:
    """Fetch or create a user for a verified Google OIDC subject."""
    if not google_sub:
        raise ValueError("Google user subject must not be empty.")

    global _google_sub_index_ready
    users = _users()
    if not _google_sub_index_ready:
        users.create_index("google_sub", unique=True, sparse=True)
        _google_sub_index_ready = True

    now = datetime.datetime.utcnow()
    fields = {"last_login_at": now}
    if email:
        fields["email"] = email
    if display_name:
        fields["display_name"] = display_name

    update = {
        "$set": fields,
        "$setOnInsert": {
            "user_id": str(uuid.uuid4()),
            "google_sub": google_sub,
            "created_at": now,
            "status": "active",
            "first_project_id": None,
        },
    }

    try:
        users.update_one({"google_sub": google_sub}, update, upsert=True)
    except DuplicateKeyError:
        # Another session may have created this Google user at the same time.
        users.update_one({"google_sub": google_sub}, {"$set": fields}, upsert=False)

    user = users.find_one({"google_sub": google_sub})
    if user is None:
        raise RuntimeError("Google user record could not be loaded after sign-in.")
    return user


def update_last_login(user_id: str) -> None:
    """Stamp the last_login_at field to now."""
    _users().update_one(
        {"user_id": user_id},
        {"$set": {"last_login_at": datetime.datetime.utcnow()}},
    )


# ---------------------------------------------------------------------------
# OTP sessions collection
# ---------------------------------------------------------------------------

def _otp_sessions():
    return get_database()["otp_sessions"]


def create_otp_session(phone_number: str, otp_code: str, ttl_seconds: int = 300) -> str:
    """
    Store an OTP session and return the session_token.
    The record expires after `ttl_seconds` (default 5 minutes).
    """
    now = datetime.datetime.utcnow()
    token = str(uuid.uuid4())
    doc = {
        "session_token": token,
        "phone_number": phone_number,
        "otp_code": otp_code,
        "created_at": now,
        "expires_at": now + datetime.timedelta(seconds=ttl_seconds),
        "verified": False,
        "attempts": 0,
    }
    _otp_sessions().insert_one(doc)
    return token


def verify_otp(session_token: str, otp_code: str) -> dict:
    """
    Verify an OTP code for a given session token.
    Returns {"ok": True, "phone_number": ...} on success, or {"ok": False, "reason": ...}.
    Max 5 attempts per session.
    """
    now = datetime.datetime.utcnow()
    record = _otp_sessions().find_one({"session_token": session_token, "verified": False})

    if record is None:
        return {"ok": False, "reason": "Session not found or already used."}

    if record["expires_at"] < now:
        return {"ok": False, "reason": "OTP has expired. Please request a new one."}

    if record["attempts"] >= 5:
        return {"ok": False, "reason": "Too many failed attempts. Please request a new OTP."}

    # Increment attempt counter
    _otp_sessions().update_one(
        {"session_token": session_token},
        {"$inc": {"attempts": 1}},
    )

    if record["otp_code"] != otp_code.strip():
        return {"ok": False, "reason": "Incorrect OTP. Please try again."}

    # Mark as verified
    _otp_sessions().update_one(
        {"session_token": session_token},
        {"$set": {"verified": True}},
    )
    return {"ok": True, "phone_number": record["phone_number"]}


# ---------------------------------------------------------------------------
# Projects collection
# ---------------------------------------------------------------------------

def _projects():
    return get_database()["projects"]


def _first_project_id(user_id: str) -> str | None:
    """Return and persist the account's first project id for legacy users."""
    users = _users()
    user = users.find_one({"user_id": user_id})
    if user is None:
        raise ValueError("The project owner account could not be found.")

    first_project_id = user.get("first_project_id")
    if first_project_id:
        return first_project_id

    first_project = _projects().find_one(
        {"user_id": user_id},
        sort=[("created_at", 1)],
    )
    if first_project:
        first_project_id = first_project["project_id"]
    elif "first_project_id" not in user:
        old_payment = _publish_payments().find_one(
            {"user_id": user_id},
            sort=[("created_at", 1)],
        )
        first_project_id = (old_payment or {}).get("project_id")
    else:
        return None

    if not first_project_id:
        return None

    users.update_one(
        {
            "user_id": user_id,
            "$or": [
                {"first_project_id": {"$exists": False}},
                {"first_project_id": None},
            ],
        },
        {"$set": {"first_project_id": first_project_id}},
    )
    user = users.find_one({"user_id": user_id})
    return (user or {}).get("first_project_id") or first_project_id


def is_first_project(user_id: str, project_id: str) -> bool:
    """Whether this project is the account's permanently recorded first project."""
    return _first_project_id(user_id) == project_id


def create_project(
    user_id: str,
    project_name: str,
    site_data: dict | None = None,
    project_type: str = "business",
    template_id: int | None = None,
    deployment: dict | None = None,
) -> dict:
    """Create a new project record linked to a user and return it."""
    if project_type not in {"business", "student_portfolio"}:
        raise ValueError("project_type must be 'business' or 'student_portfolio'.")
    now = datetime.datetime.utcnow()
    project_id = str(uuid.uuid4())
    first_project_id = _first_project_id(user_id)
    if first_project_id is None:
        result = _users().update_one(
            {
                "user_id": user_id,
                "$or": [
                    {"first_project_id": {"$exists": False}},
                    {"first_project_id": None},
                ],
            },
            {
                "$set": {
                    "first_project_id": project_id,
                    "first_project_created_at": now,
                }
            },
        )
        if result.modified_count:
            first_project_id = project_id
        else:
            first_project_id = _first_project_id(user_id)
    doc = {
        "project_id": project_id,
        "user_id": user_id,
        "project_name": project_name,
        "project_type": project_type,
        "status": "draft",
        "created_at": now,
        "updated_at": now,
        "site_data": site_data or {},
        "template_id": template_id,
        "deployment": {
            "live_url": "",
            "netlify_site_id": "",
            "is_published": False,
            "updated_in_place": False,
            **(deployment or {}),
        },
        "version": 1,
    }
    _projects().insert_one(doc)
    return doc


def get_projects_by_user(user_id: str) -> list[dict]:
    """Return all projects belonging to a user, newest first."""
    cursor = _projects().find(
        {"user_id": user_id},
        sort=[("updated_at", DESCENDING)],
    )
    projects = list(cursor)
    if projects:
        _first_project_id(user_id)
    return projects


def get_project(project_id: str, user_id: str) -> dict | None:
    """Return a single project if it belongs to the given user."""
    return _projects().find_one({"project_id": project_id, "user_id": user_id})


def update_project(project_id: str, user_id: str, updates: dict) -> None:
    """
    Apply a partial update to a project.
    Only updates fields provided in `updates`.
    Always increments the version and stamps updated_at.
    """
    updates["updated_at"] = datetime.datetime.utcnow()
    _projects().update_one(
        {"project_id": project_id, "user_id": user_id},
        {"$set": updates, "$inc": {"version": 1}},
    )


def set_project_deployment(project_id: str, user_id: str, live_url: str, netlify_site_id: str) -> None:
    """Save deployment info to a project after it goes live."""
    _projects().update_one(
        {"project_id": project_id, "user_id": user_id},
        {
            "$set": {
                "deployment.live_url": live_url,
                "deployment.netlify_site_id": netlify_site_id,
                "deployment.is_published": True,
                "deployment.updated_in_place": True,
                "status": "published",
                "updated_at": datetime.datetime.utcnow(),
            },
            "$inc": {"version": 1},
        },
    )


def _publish_payments():
    return get_database()["publish_payments"]


def create_publish_payment(
    reference_id: str,
    user_id: str,
    project_id: str,
    payment_link_id: str,
    short_url: str,
    amount_paise: int,
) -> None:
    """Persist the Razorpay link against the account and project that initiated it."""
    now = datetime.datetime.utcnow()
    _publish_payments().insert_one({
        "reference_id": reference_id,
        "user_id": user_id,
        "project_id": project_id,
        "payment_link_id": payment_link_id,
        "short_url": short_url,
        "amount_paise": amount_paise,
        "status": "pending",
        "created_at": now,
        "expires_at": now + datetime.timedelta(minutes=30),
    })


def get_publish_payment(reference_id: str) -> dict | None:
    return _publish_payments().find_one({"reference_id": reference_id})


def get_paid_publish_payment(user_id: str, project_id: str) -> dict | None:
    return _publish_payments().find_one(
        {
            "user_id": user_id,
            "project_id": project_id,
            "status": {"$in": ["paid", "completed"]},
        },
        sort=[("created_at", DESCENDING)],
    )


def get_project_publish_payment(user_id: str, project_id: str) -> dict | None:
    """Return the single project payment record, regardless of payment status."""
    return _publish_payments().find_one(
        {"user_id": user_id, "project_id": project_id},
        sort=[("created_at", DESCENDING)],
    )


def get_pending_publish_payment(user_id: str, project_id: str) -> dict | None:
    return _publish_payments().find_one(
        {
            "user_id": user_id,
            "project_id": project_id,
            "status": "pending",
            "expires_at": {"$gt": datetime.datetime.utcnow()},
        },
        sort=[("created_at", DESCENDING)],
    )


def mark_publish_payment_paid(
    reference_id: str, user_id: str, payment_id: str | None
) -> bool:
    """Move a verified charge to paid without overwriting a completed payment."""
    updates = {
        "status": "paid",
        "paid_at": datetime.datetime.utcnow(),
    }
    if payment_id:
        updates["payment_id"] = payment_id
    result = _publish_payments().update_one(
        {
            "reference_id": reference_id,
            "user_id": user_id,
            "status": "pending",
        },
        {"$set": updates},
    )
    return result.modified_count == 1


def complete_publish_payment(reference_id: str, user_id: str) -> None:
    """Mark a paid publish charge fulfilled after a successful deployment."""
    _publish_payments().update_one(
        {"reference_id": reference_id, "user_id": user_id, "status": "paid"},
        {"$set": {"status": "completed", "completed_at": datetime.datetime.utcnow()}},
    )


def delete_project(project_id: str, user_id: str) -> None:
    """Hard-delete a project (admin / user action)."""
    project = get_project(project_id, user_id)
    if project is None:
        return

    # Clean up image assets saved by older versions of the app.
    file_id = (project.get("assets") or {}).get("showcase_image_id")
    if file_id:
        from bson import ObjectId
        from gridfs import GridFSBucket

        GridFSBucket(get_database(), bucket_name="project_assets").delete(ObjectId(file_id))

    _projects().delete_one({"project_id": project_id, "user_id": user_id})
