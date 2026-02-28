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

tags_metadata = [
    {
        "name": "画面",
        "description": "HTMLページの配信。",
    },
    {
        "name": "認証",
        "description": "Discord OAuthログインとセッション操作。",
    },
    {
        "name": "参照",
        "description": "ログインユーザー情報・ギルド一覧の取得。",
    },
    {
        "name": "編集",
        "description": "トリガーやセリフ、メディア返信の編集。",
    },
]

app = FastAPI(
    title="ペルソナ管理API",
    description=(
        "Discord連携を使ってペルソナのトリガー/セリフ/メディア返信を編集します。"
        " 先に /login でDiscord認証を行い、同じブラウザで /docs を利用してください。"
    ),
    swagger_ui_parameters={"lang": "ja"},
    openapi_tags=tags_metadata,
)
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
    persona_key: str = Field(
        min_length=1,
        max_length=64,
        description="カスタムペルソナのキー（英数字推奨）。",
        example="arisu_alt",
    )
    display_name: str = Field(
        min_length=1,
        max_length=64,
        description="表示名。Webhookの名前に使われます。",
        example="アリス(別衣装)",
    )
    avatar_url: Optional[HttpUrl] = Field(
        default=None,
        description="WebhookのアバターURL（任意）。",
        example="https://example.com/avatar.png",
    )
    response_rate: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="反応率（0.0〜1.0）。",
        example=0.7,
    )


class TriggerCreate(BaseModel):
    trigger: str = Field(
        min_length=1,
        max_length=128,
        description="反応させたいトリガー語。",
        example="アリス",
    )
    weight: int = Field(
        default=1,
        ge=1,
        le=100,
        description="トリガー優先度。数値が高いほど選ばれやすい。",
        example=3,
    )


class ReplyCreate(BaseModel):
    content: Optional[str] = Field(
        default=None,
        max_length=2000,
        description="返信メッセージ本文（任意）。",
        example="こんにちは！",
    )
    media_url: Optional[HttpUrl] = Field(
        default=None,
        description="画像/GIFのURL（任意）。",
        example="https://example.com/reaction.gif",
    )
    media_type: Optional[str] = Field(
        default=None,
        max_length=32,
        description="メディア種別（任意）。例: image/gif",
        example="image/gif",
    )
    weight: int = Field(
        default=1,
        ge=1,
        le=100,
        description="返信候補の重み。数値が高いほど選ばれやすい。",
        example=2,
    )


class ResponseRateUpdate(BaseModel):
    response_rate: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="反応率（0.0〜1.0）。",
        example=0.5,
    )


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
        f"&scope=identify%20guilds"
        f"&state={state}"
    )


@app.get("/", summary="ランディングページ", tags=["画面"])
async def landing() -> HTMLResponse:
    return render_template("index.html")


@app.get("/dashboard/discord/user", summary="ダッシュボード画面", tags=["画面"])
async def dashboard_user() -> HTMLResponse:
    return render_template("dashboard_user.html")


@app.get("/login", summary="Discordログイン開始", tags=["認証"])
async def login(request: Request, next: str = "/"):
    state = secrets.token_urlsafe(16)
    request.session["oauth_state"] = state
    request.session["post_login_redirect"] = next
    return RedirectResponse(build_authorize_url(state))


@app.get("/oauth/callback", summary="Discord OAuth コールバック", tags=["認証"])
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
    request.session["access_token"] = token
    next_url = request.session.get("post_login_redirect", "/")
    return RedirectResponse(next_url)


@app.get("/logout", summary="ログアウト", tags=["認証"])
async def logout(request: Request) -> RedirectResponse:
    request.session.clear()
    return RedirectResponse("/")


@app.get("/api/me", summary="ログイン中ユーザー取得", tags=["参照"])
async def api_me(request: Request) -> dict:
    user = request.session.get("user")
    if not user:
        raise HTTPException(status_code=401, detail="not logged in")
    return {"user": user}


@app.get("/api/guilds", summary="ギルド一覧取得", tags=["参照"])
async def api_guilds(request: Request) -> dict:
    user = request.session.get("user")
    token = request.session.get("access_token")
    if not user or not token:
        raise HTTPException(status_code=401, detail="not logged in")

    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{DISCORD_API_BASE}/users/@me/guilds",
            headers={"Authorization": f"Bearer {token}"},
        )
        if resp.status_code != 200:
            raise HTTPException(status_code=401, detail="token expired")

        guilds = resp.json()

        bot_resp = await client.get(
            f"{DISCORD_API_BASE}/users/@me/guilds",
            headers={"Authorization": f"Bot {BOT_TOKEN}"},
        )
        if bot_resp.status_code != 200:
            return {"guilds": [], "bot_error": bot_resp.status_code}

        bot_guilds = bot_resp.json()
        bot_ids = {guild["id"] for guild in bot_guilds}

    for guild in guilds:
        guild["bot_in_guild"] = guild["id"] in bot_ids

    return {"guilds": guilds}


async def require_member(guild_id: int, user_id: str) -> None:
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{DISCORD_API_BASE}/guilds/{guild_id}/members/{user_id}",
            headers={"Authorization": f"Bot {BOT_TOKEN}"},
        )
    if resp.status_code != 200:
        raise HTTPException(status_code=403, detail="not a guild member")


@app.post(
    "/guilds/{guild_id}/personas",
    summary="カスタムペルソナ作成",
    description="ベース人格と衝突しないキーで新規ペルソナを作成します。",
    tags=["編集"],
)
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


@app.post(
    "/guilds/{guild_id}/personas/{persona_key}/triggers",
    summary="トリガー追加",
    description="指定ペルソナにトリガー語を追加します。",
    tags=["編集"],
)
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


@app.post(
    "/guilds/{guild_id}/personas/{persona_key}/replies",
    summary="セリフ/メディア返信追加",
    description="セリフ本文またはメディアURLのどちらかを指定して追加します。",
    tags=["編集"],
)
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


@app.post(
    "/guilds/{guild_id}/personas/{persona_key}/response-rate",
    summary="反応率更新",
    description="指定ペルソナの反応率を更新します。",
    tags=["編集"],
)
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
