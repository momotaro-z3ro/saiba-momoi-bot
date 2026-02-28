import os
import secrets
from pathlib import Path
from typing import Optional

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, HttpUrl
from starlette.middleware.sessions import SessionMiddleware
from dotenv import load_dotenv

from app.config import DATABASE_PATH, PERSONAS
from infra.db import Database
from services.guild_persona_admin import GuildPersonaAdmin, PersonaCreation

load_dotenv()


DISCORD_API_BASE = "https://discord.com/api"

CLIENT_ID = os.getenv("DISCORD_CLIENT_ID")
CLIENT_SECRET = os.getenv("DISCORD_CLIENT_SECRET")
REDIRECT_URI = os.getenv("DISCORD_OAUTH_REDIRECT_URI")
BOT_TOKEN = os.getenv("DISCORD_TOKEN")
SESSION_SECRET = os.getenv("WEB_SESSION_SECRET")

if not CLIENT_ID or not CLIENT_SECRET or not REDIRECT_URI:
    raise RuntimeError("Discord OAuth env is missing")

if not BOT_TOKEN:
    raise RuntimeError("DISCORD_TOKEN is missing")

if not SESSION_SECRET:
    raise RuntimeError("WEB_SESSION_SECRET is missing")


db = Database(DATABASE_PATH)
admin = GuildPersonaAdmin(db)
BASE_PERSONA_KEYS = {persona.key for persona in PERSONAS}

app = FastAPI(title="Persona Admin API")
app.add_middleware(SessionMiddleware, secret_key=SESSION_SECRET)
BASE_DIR = Path(__file__).resolve().parent
TEMPLATE_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def render_template(filename: str) -> HTMLResponse:
    path = TEMPLATE_DIR / filename
    if not path.exists():
        raise HTTPException(status_code=404, detail="page not found")
    return HTMLResponse(path.read_text(encoding="utf-8"))


class PersonaCreate(BaseModel):
    persona_key: str = Field(min_length=1, max_length=64)
    display_name: str = Field(min_length=1, max_length=64)
    avatar_url: Optional[HttpUrl] = None
    response_rate: float = Field(default=1.0, ge=0.0, le=1.0)


class TriggerCreate(BaseModel):
    trigger: str = Field(min_length=1, max_length=128)
    weight: int = Field(default=1, ge=1, le=100)


class ReplyCreate(BaseModel):
    content: Optional[str] = Field(default=None, max_length=2000)
    media_url: Optional[HttpUrl] = None
    media_type: Optional[str] = Field(default=None, max_length=32)
    weight: int = Field(default=1, ge=1, le=100)


class ResponseRateUpdate(BaseModel):
    response_rate: float = Field(default=1.0, ge=0.0, le=1.0)


@app.on_event("startup")
async def startup() -> None:
    await db.connect()
    await db.init_schema()


@app.on_event("shutdown")
async def shutdown() -> None:
    await db.close()


def get_user(request: Request) -> dict:
    user = request.session.get("user")
    if not user:
        raise HTTPException(status_code=401, detail="not logged in")
    return user


def build_authorize_url(state: str) -> str:
    return (
        f"{DISCORD_API_BASE}/oauth2/authorize"
        f"?client_id={CLIENT_ID}"
        f"&redirect_uri={REDIRECT_URI}"
        f"&response_type=code"
        f"&scope=identify"
        f"&state={state}"
    )


@app.get("/")
async def landing() -> HTMLResponse:
    return render_template("index.html")


@app.get("/dashboard/discord/user")
async def dashboard_user() -> HTMLResponse:
    return render_template("dashboard_user.html")


@app.get("/login")
async def login(request: Request, next: str = "/"):
    state = secrets.token_urlsafe(16)
    request.session["oauth_state"] = state
    request.session["post_login_redirect"] = next
    return RedirectResponse(build_authorize_url(state))


@app.get("/oauth/callback")
async def oauth_callback(request: Request, code: str, state: str):
    if state != request.session.get("oauth_state"):
        raise HTTPException(status_code=403, detail="invalid state")

    async with httpx.AsyncClient() as client:
        token_resp = await client.post(
            f"{DISCORD_API_BASE}/oauth2/token",
            data={
                "client_id": CLIENT_ID,
                "client_secret": CLIENT_SECRET,
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": REDIRECT_URI,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        token_resp.raise_for_status()
        token = token_resp.json()["access_token"]

        user_resp = await client.get(
            f"{DISCORD_API_BASE}/users/@me",
            headers={"Authorization": f"Bearer {token}"},
        )
        user_resp.raise_for_status()
        user = user_resp.json()

    request.session["user"] = {"id": user["id"], "username": user.get("username")}
    next_url = request.session.get("post_login_redirect", "/")
    return RedirectResponse(next_url)


async def require_member(guild_id: int, user_id: str) -> None:
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{DISCORD_API_BASE}/guilds/{guild_id}/members/{user_id}",
            headers={"Authorization": f"Bot {BOT_TOKEN}"},
        )
    if resp.status_code != 200:
        raise HTTPException(status_code=403, detail="not a guild member")


@app.post("/guilds/{guild_id}/personas")
async def create_persona(
    guild_id: int,
    payload: PersonaCreate,
    user: dict = Depends(get_user),
):
    await require_member(guild_id, user["id"])
    if payload.persona_key.lower() in BASE_PERSONA_KEYS:
        raise HTTPException(status_code=400, detail="persona key is reserved")
    await admin.upsert_persona(
        guild_id,
        PersonaCreation(
            persona_key=payload.persona_key.lower(),
            display_name=payload.display_name,
            avatar_url=str(payload.avatar_url) if payload.avatar_url else None,
            response_rate=payload.response_rate,
        ),
        created_by=int(user["id"]),
        is_custom=True,
    )
    return {"ok": True}


@app.post("/guilds/{guild_id}/personas/{persona_key}/triggers")
async def add_trigger(
    guild_id: int,
    persona_key: str,
    payload: TriggerCreate,
    user: dict = Depends(get_user),
):
    await require_member(guild_id, user["id"])
    await admin.add_trigger(
        guild_id,
        persona_key.lower(),
        payload.trigger,
        payload.weight,
        created_by=int(user["id"]),
    )
    return {"ok": True}


@app.post("/guilds/{guild_id}/personas/{persona_key}/replies")
async def add_reply(
    guild_id: int,
    persona_key: str,
    payload: ReplyCreate,
    user: dict = Depends(get_user),
):
    await require_member(guild_id, user["id"])
    if not payload.content and not payload.media_url:
        raise HTTPException(status_code=400, detail="content or media_url is required")

    await admin.add_reply(
        guild_id,
        persona_key.lower(),
        payload.content,
        str(payload.media_url) if payload.media_url else None,
        payload.media_type,
        payload.weight,
        created_by=int(user["id"]),
    )
    return {"ok": True}


@app.post("/guilds/{guild_id}/personas/{persona_key}/response-rate")
async def update_response_rate(
    guild_id: int,
    persona_key: str,
    payload: ResponseRateUpdate,
    user: dict = Depends(get_user),
):
    await require_member(guild_id, user["id"])
    await admin.set_response_rate(
        guild_id,
        persona_key.lower(),
        payload.response_rate,
        created_by=int(user["id"]),
    )
    return {"ok": True}
