from fastapi import FastAPI, HTTPException, Header
from pydantic import BaseModel
from openai import OpenAI
from dotenv import load_dotenv
from datetime import datetime
from uuid import uuid4
import secrets
import os

# To start the local server
# uvicorn main:app --reload --host 0.0.0.0 --port 8000

# Notes on what to do next
# Work on including new users and maybe separating validation into its own function for clean coding

load_dotenv()

# 1) Map tokens -> app IDs
TOKEN_TO_APP = {
    os.getenv("APP_TOKEN_BRIGHTNOTE"): "brightnote",
    os.getenv("APP_TOKEN_QUIZZICAL"): "quizzical",
    os.getenv("APP_TOKEN_QUESTIFY"): "questify",
}
TOKEN_TO_APP = {k: v for k, v in TOKEN_TO_APP.items() if k}

if not TOKEN_TO_APP:
    raise RuntimeError("No APP_TOKEN_* env vars found.")

# 2) Map app IDs -> OpenAI keys
APP_TO_OPENAI_KEY = {
    "brightnote": os.getenv("OPENAI_KEY_BRIGHTNOTE"),
    "quizzical": os.getenv("OPENAI_KEY_QUIZZICAL"),
    "questify": os.getenv("OPENAI_KEY_QUESTIFY"),
}

for app_id, key in APP_TO_OPENAI_KEY.items():
    if not key:
        raise RuntimeError(f"Missing OpenAI key for app '{app_id}'")

# 3) Build one client per app
CLIENTS = {
    app_id: OpenAI(api_key=key)
    for app_id, key in APP_TO_OPENAI_KEY.items()
}

class UserRecord(BaseModel):
    user_id: str
    app_id: str
    status: str = "active"
    usage_count: int = 0
    violation_count: int = 0

USERS: dict[str, UserRecord] = {}

# 4) Very simple in-memory user store for now
BRIGHTNOTE_DEV_KEY = os.getenv("BRIGHTNOTE_DEV_USER_KEY")

USERS = {}
if BRIGHTNOTE_DEV_KEY:
    USERS[BRIGHTNOTE_DEV_KEY] = {
        "user_id": "brightnote_dev_1",
        "app_id": "brightnote",
        "status": "active",
        "usage_count": 0,
        "violation_count": 0,
    }
else:
    raise RuntimeError("BRIGHTNOTE_DEV_USER_KEY is missing in .env")

app = FastAPI()

class ChatRequest(BaseModel):
    message: str

class ChatResponse(BaseModel):
    reply: str
    app_id: str
    user_id: str

@app.get("/health")
def health():
    return {"status": "ok"}

class RegisterResponse(BaseModel):
    api_key: str
    user_id: str
    app_id: str


@app.post("/register", response_model=RegisterResponse)
def register(
        x_bn_app: str | None = Header(default=None, alias="X-BN-App"),
):
    # Must be a known app
    if not x_bn_app or x_bn_app not in TOKEN_TO_APP:
        raise HTTPException(status_code=401, detail="Invalid or missing X-BN-App token")

    app_id = TOKEN_TO_APP[x_bn_app]

    # Generate a random API key for this user
    api_key = f"{app_id}_user_{secrets.token_urlsafe(24)}"
    user_id = str(uuid4())

    user = UserRecord(
        user_id=user_id,
        app_id=app_id,
        status="active",
        usage_count=0,
        violation_count=0,
    )

    USERS[api_key] = user

    print(f"New user registered: app={app_id} user_id={user_id}")

    return RegisterResponse(
        api_key=api_key,
        user_id=user_id,
        app_id=app_id,
    )

@app.post("/chat", response_model=ChatResponse)
def chat(
        req: ChatRequest,
        x_bn_app: str | None = Header(default=None, alias="X-BN-App"),
        authorization: str | None = Header(default=None, alias="Authorization"),
):
    # 5) Validate app token
    if not x_bn_app or x_bn_app not in TOKEN_TO_APP:
        raise HTTPException(status_code=401, detail="Invalid or missing X-BN-App token")

    app_id = TOKEN_TO_APP[x_bn_app]

    # 2) Validate user API key
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")

    raw_key = authorization.removeprefix("Bearer").strip()

    user = USERS.get(raw_key)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid API key")

    if user.status != "active":
        raise HTTPException(status_code=403, detail="Account locked")

    # Ensure this user is allowed to use this app
    if user.app_id != app_id:
        raise HTTPException(status_code=403, detail="API key not valid for this app")

    # Track usage (in-memory for now)
    user.usage_count += 1

    print(
        f"[{datetime.now().isoformat()}] app={app_id} user={user.user_id} "
        f"usage={user.usage_count} message={req.message!r}"
    )

    # 6) Choose the right OpenAI client for this app
    client = CLIENTS.get(app_id)
    if client is None:
        raise HTTPException(status_code=500, detail=f"No client configured for app '{app_id}'")

    # 7) App-specific behavior (later we’ll make these richer)
    if app_id == "brightnote":
        system_prompt = "You are a kind, encouraging praise assistant. Keep it short and sincere."
    elif app_id == "quizzical":
        system_prompt = "You are a quiz assistant. Ask questions and give brief feedback."
    elif app_id == "questify":
        system_prompt = "You help break big goals into small daily quests with XP-style rewards."
    else:
        system_prompt = "You are a helpful assistant."

    completion = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": req.message},
        ],
    )

    text = completion.choices[0].message.content or "No reply"

    return ChatResponse(
        reply=text,
        app_id=app_id,
        user_id=user["user_id"],
    )
