"""
High School Management System API

A super simple FastAPI application that allows students to view and sign up
for extracurricular activities at Mergington High School.
"""

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from pydantic import BaseModel
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

app = FastAPI(title="Mergington High School API",
              description="API for viewing and signing up for extracurricular activities")

# Mount the static files directory
current_dir = Path(__file__).parent
app.mount("/static", StaticFiles(directory=os.path.join(Path(__file__).parent,
          "static")), name="static")

SESSION_COOKIE = "teacher_session"
SESSION_LIFETIME = 8 * 60 * 60
PASSWORD_HASH_ITERATIONS = 600_000


class TeacherLogin(BaseModel):
    username: str
    password: str


def hash_teacher_password(password: str) -> str:
    """Create the password hash used by the TEACHER_PASSWORD_HASH setting."""
    salt = secrets.token_bytes(16)
    password_hash = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PASSWORD_HASH_ITERATIONS
    )
    salt_text = base64.b64encode(salt).decode("ascii")
    hash_text = base64.b64encode(password_hash).decode("ascii")
    return f"pbkdf2_sha256${PASSWORD_HASH_ITERATIONS}${salt_text}${hash_text}"


def _get_auth_config():
    username = os.environ.get("TEACHER_USERNAME", "")
    password_hash = os.environ.get("TEACHER_PASSWORD_HASH", "")
    session_secret = os.environ.get("SESSION_SECRET", "").encode("utf-8")
    if not username or not password_hash or len(session_secret) < 32:
        return None
    return username, password_hash, session_secret


def _secure_cookie() -> bool:
    return os.environ.get("SESSION_COOKIE_SECURE", "true").lower() != "false"


def _verify_password(password: str, encoded_hash: str) -> bool:
    algorithm, iterations_text, salt_text, expected_hash_text = encoded_hash.split("$")
    if algorithm != "pbkdf2_sha256" or int(iterations_text) != PASSWORD_HASH_ITERATIONS:
        raise ValueError("Invalid teacher password hash configuration")

    salt = base64.b64decode(salt_text, validate=True)
    expected_hash = base64.b64decode(expected_hash_text, validate=True)
    if len(salt) != 16 or len(expected_hash) != hashlib.sha256().digest_size:
        raise ValueError("Invalid teacher password hash configuration")

    actual_hash = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PASSWORD_HASH_ITERATIONS
    )
    return hmac.compare_digest(actual_hash, expected_hash)


def _encode_urlsafe(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _decode_urlsafe(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _create_session(username: str, session_secret: bytes) -> str:
    payload = json.dumps(
        {"username": username, "expires": int(time.time()) + SESSION_LIFETIME},
        separators=(",", ":"),
    ).encode("utf-8")
    encoded_payload = _encode_urlsafe(payload)
    signature = hmac.new(
        session_secret, encoded_payload.encode("ascii"), hashlib.sha256
    ).digest()
    return f"{encoded_payload}.{_encode_urlsafe(signature)}"


def _is_authenticated(request: Request) -> bool:
    auth_config = _get_auth_config()
    token = request.cookies.get(SESSION_COOKIE)
    if auth_config is None or token is None:
        return False

    username, _, session_secret = auth_config
    try:
        encoded_payload, encoded_signature = token.split(".")
        signature = _decode_urlsafe(encoded_signature)
        expected_signature = hmac.new(
            session_secret, encoded_payload.encode("ascii"), hashlib.sha256
        ).digest()
        if not hmac.compare_digest(signature, expected_signature):
            return False

        payload = json.loads(_decode_urlsafe(encoded_payload))
    except (ValueError, UnicodeError):
        return False

    if not isinstance(payload, dict):
        return False
    session_username = payload.get("username")
    expires = payload.get("expires")
    return (
        isinstance(session_username, str)
        and hmac.compare_digest(
            session_username.encode("utf-8"), username.encode("utf-8")
        )
        and isinstance(expires, int)
        and not isinstance(expires, bool)
        and expires > int(time.time())
    )


def require_teacher(request: Request) -> None:
    if not _is_authenticated(request):
        raise HTTPException(status_code=401, detail="Teacher login required")


@app.post("/auth/login")
def login(credentials: TeacherLogin, response: Response):
    auth_config = _get_auth_config()
    if auth_config is None:
        raise HTTPException(
            status_code=503, detail="Teacher authentication is not configured"
        )

    username, password_hash, session_secret = auth_config
    try:
        password_matches = _verify_password(credentials.password, password_hash)
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=503, detail="Teacher authentication is not configured"
        ) from None

    if not (
        hmac.compare_digest(
            credentials.username.encode("utf-8"), username.encode("utf-8")
        )
        and password_matches
    ):
        raise HTTPException(status_code=401, detail="Invalid username or password")

    response.set_cookie(
        key=SESSION_COOKIE,
        value=_create_session(username, session_secret),
        max_age=SESSION_LIFETIME,
        httponly=True,
        secure=_secure_cookie(),
        samesite="strict",
        path="/",
    )
    return {"authenticated": True}


@app.get("/auth/status")
def auth_status(request: Request):
    return {"authenticated": _is_authenticated(request)}


@app.post("/auth/logout")
def logout(response: Response):
    response.delete_cookie(
        key=SESSION_COOKIE,
        httponly=True,
        secure=_secure_cookie(),
        samesite="strict",
        path="/",
    )
    return {"authenticated": False}


# In-memory activity database
activities = {
    "Chess Club": {
        "description": "Learn strategies and compete in chess tournaments",
        "schedule": "Fridays, 3:30 PM - 5:00 PM",
        "max_participants": 12,
        "participants": ["michael@mergington.edu", "daniel@mergington.edu"]
    },
    "Programming Class": {
        "description": "Learn programming fundamentals and build software projects",
        "schedule": "Tuesdays and Thursdays, 3:30 PM - 4:30 PM",
        "max_participants": 20,
        "participants": ["emma@mergington.edu", "sophia@mergington.edu"]
    },
    "Gym Class": {
        "description": "Physical education and sports activities",
        "schedule": "Mondays, Wednesdays, Fridays, 2:00 PM - 3:00 PM",
        "max_participants": 30,
        "participants": ["john@mergington.edu", "olivia@mergington.edu"]
    },
    "Soccer Team": {
        "description": "Join the school soccer team and compete in matches",
        "schedule": "Tuesdays and Thursdays, 4:00 PM - 5:30 PM",
        "max_participants": 22,
        "participants": ["liam@mergington.edu", "noah@mergington.edu"]
    },
    "Basketball Team": {
        "description": "Practice and play basketball with the school team",
        "schedule": "Wednesdays and Fridays, 3:30 PM - 5:00 PM",
        "max_participants": 15,
        "participants": ["ava@mergington.edu", "mia@mergington.edu"]
    },
    "Art Club": {
        "description": "Explore your creativity through painting and drawing",
        "schedule": "Thursdays, 3:30 PM - 5:00 PM",
        "max_participants": 15,
        "participants": ["amelia@mergington.edu", "harper@mergington.edu"]
    },
    "Drama Club": {
        "description": "Act, direct, and produce plays and performances",
        "schedule": "Mondays and Wednesdays, 4:00 PM - 5:30 PM",
        "max_participants": 20,
        "participants": ["ella@mergington.edu", "scarlett@mergington.edu"]
    },
    "Math Club": {
        "description": "Solve challenging problems and participate in math competitions",
        "schedule": "Tuesdays, 3:30 PM - 4:30 PM",
        "max_participants": 10,
        "participants": ["james@mergington.edu", "benjamin@mergington.edu"]
    },
    "Debate Team": {
        "description": "Develop public speaking and argumentation skills",
        "schedule": "Fridays, 4:00 PM - 5:30 PM",
        "max_participants": 12,
        "participants": ["charlotte@mergington.edu", "henry@mergington.edu"]
    }
}


@app.get("/")
def root():
    return RedirectResponse(url="/static/index.html")


@app.get("/activities")
def get_activities():
    return activities


@app.post("/activities/{activity_name}/signup")
def signup_for_activity(
    activity_name: str, email: str, _: None = Depends(require_teacher)
):
    """Sign up a student for an activity"""
    # Validate activity exists
    if activity_name not in activities:
        raise HTTPException(status_code=404, detail="Activity not found")

    # Get the specific activity
    activity = activities[activity_name]

    # Validate student is not already signed up
    if email in activity["participants"]:
        raise HTTPException(
            status_code=400,
            detail="Student is already signed up"
        )

    # Add student
    activity["participants"].append(email)
    return {"message": f"Signed up {email} for {activity_name}"}


@app.delete("/activities/{activity_name}/unregister")
def unregister_from_activity(
    activity_name: str, email: str, _: None = Depends(require_teacher)
):
    """Unregister a student from an activity"""
    # Validate activity exists
    if activity_name not in activities:
        raise HTTPException(status_code=404, detail="Activity not found")

    # Get the specific activity
    activity = activities[activity_name]

    # Validate student is signed up
    if email not in activity["participants"]:
        raise HTTPException(
            status_code=400,
            detail="Student is not signed up for this activity"
        )

    # Remove student
    activity["participants"].remove(email)
    return {"message": f"Unregistered {email} from {activity_name}"}
