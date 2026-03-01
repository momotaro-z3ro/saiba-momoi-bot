import os
import secrets
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import httpx
from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile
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
UPLOAD_DIR = STATIC_DIR / "uploads"
ALLOWED_AVATAR_TYPES = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/gif": ".gif",
    "image/webp": ".webp",
}
MAX_AVATAR_SIZE = int(os.getenv("MAX_AVATAR_SIZE_MB", "8")) * 1024 * 1024
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL")

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def render_template(filename: str) -> HTMLResponse:
    path = TEMPLATE_DIR / filename
    if not path.exists():
        raise HTTPException(status_code=404, detail="page not found")
    return HTMLResponse(path.read_text(encoding="utf-8"))


def build_public_url(request: Request, path: str) -> str:
    base = PUBLIC_BASE_URL or str(request.base_url).rstrip("/")
    return f"{base}{path}"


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


class PersonaMetaUpdate(BaseModel):
    display_name: Optional[str] = Field(
        default=None,
        max_length=64,
        description="表示名（変更する場合）。",
    )
    avatar_url: Optional[HttpUrl] = Field(
        default=None,
        description="アバターURL（変更する場合）。",
    )
    response_rate: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="反応率（変更する場合）。",
    )
    clear_avatar: bool = Field(
        default=False,
        description="アバターURLをクリアする場合に true。",
    )


class TriggerUpdate(BaseModel):
    trigger: Optional[str] = Field(
        default=None,
        max_length=128,
        description="トリガー語（変更する場合）。",
    )
    weight: Optional[int] = Field(
        default=None,
        ge=1,
        le=100,
        description="重み（変更する場合）。",
    )
    enabled: Optional[bool] = Field(
        default=None,
        description="有効/無効の切り替え。",
    )


class ReplyUpdate(BaseModel):
    content: Optional[str] = Field(
        default=None,
        max_length=2000,
        description="返信本文（変更する場合）。",
    )
    media_url: Optional[HttpUrl] = Field(
        default=None,
        description="メディアURL（変更する場合）。",
    )
    media_type: Optional[str] = Field(
        default=None,
        max_length=32,
        description="メディア種別（変更する場合）。",
    )
    weight: Optional[int] = Field(
        default=None,
        ge=1,
        le=100,
        description="重み（変更する場合）。",
    )
    enabled: Optional[bool] = Field(
        default=None,
        description="有効/無効の切り替え。",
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


def find_base_persona(persona_key: str):
    for persona in PERSONAS:
        if persona.key == persona_key:
            return persona
    return None


async def upsert_persona_record(
    guild_id: int,
    persona_key: str,
    display_name: Optional[str],
    avatar_url: Optional[str],
    response_rate: float,
    is_custom: bool,
    created_by: Optional[int],
) -> None:
    now = datetime.now(timezone.utc).isoformat()
    await db.execute(
        "INSERT OR REPLACE INTO guild_persona "
        "(guild_id, persona_key, display_name, avatar_url, is_custom, response_rate, created_by, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            str(guild_id),
            persona_key,
            display_name,
            avatar_url,
            1 if is_custom else 0,
            float(response_rate),
            str(created_by) if created_by is not None else None,
            now,
        ),
    )


@app.get(
    "/guilds/{guild_id}/personas",
    summary="ペルソナ一覧取得",
    description="ベース人格とカスタム人格をまとめて取得します。",
    tags=["参照"],
)
async def list_personas(guild_id: int, user: dict = Depends(get_user)) -> dict:
    await require_member(guild_id, user["id"])
    rows = await db.fetchall(
        "SELECT persona_key, display_name, avatar_url, is_custom, response_rate "
        "FROM guild_persona WHERE guild_id=?",
        (str(guild_id),),
    )
    by_key = {row["persona_key"]: row for row in rows}

    personas = []
    for base in PERSONAS:
        row = by_key.get(base.key)
        response_rate = row.get("response_rate") if row else 1.0
        display_name = row.get("display_name") if row else None
        avatar_url = row.get("avatar_url") if row else None
        if not display_name:
            display_name = base.display_name
        if not avatar_url:
            avatar_url = base.avatar_url
        personas.append(
            {
                "key": base.key,
                "display_name": display_name,
                "avatar_url": avatar_url,
                "is_custom": False,
                "response_rate": response_rate,
            }
        )

    for row in rows:
        if int(row.get("is_custom") or 0) != 1:
            continue
        if row["persona_key"] in {p["key"] for p in personas}:
            continue
        personas.append(
            {
                "key": row["persona_key"],
                "display_name": row.get("display_name") or row["persona_key"],
                "avatar_url": row.get("avatar_url"),
                "is_custom": True,
                "response_rate": row.get("response_rate") or 1.0,
            }
        )

    personas.sort(key=lambda item: item["key"])
    return {"personas": personas}


@app.patch(
    "/guilds/{guild_id}/personas/{persona_key}",
    summary="ペルソナ更新",
    description="表示名・アバターURL・反応率を更新します。",
    tags=["編集"],
)
async def update_persona(
    guild_id: int,
    persona_key: str,
    payload: PersonaMetaUpdate,
    user: dict = Depends(get_user),
) -> dict:
    await require_member(guild_id, user["id"])
    base = find_base_persona(persona_key)
    row = await db.fetchone(
        "SELECT display_name, avatar_url, is_custom, response_rate "
        "FROM guild_persona WHERE guild_id=? AND persona_key=?",
        (str(guild_id), persona_key),
    )

    display_name = (
        payload.display_name
        if payload.display_name is not None
        else (row.get("display_name") if row else None)
    )
    if not display_name:
        display_name = base.display_name if base else persona_key

    if payload.clear_avatar:
        avatar_url = None
    elif payload.avatar_url is not None:
        avatar_url = str(payload.avatar_url)
    else:
        avatar_url = row.get("avatar_url") if row else None
        if not avatar_url and base:
            avatar_url = base.avatar_url

    if payload.response_rate is not None:
        response_rate = payload.response_rate
    else:
        response_rate = row.get("response_rate") if row else None
        response_rate = response_rate if response_rate is not None else 1.0

    is_custom = bool(row.get("is_custom")) if row else False
    if row is None and base is None:
        is_custom = True

    await upsert_persona_record(
        guild_id=guild_id,
        persona_key=persona_key,
        display_name=display_name,
        avatar_url=avatar_url,
        response_rate=response_rate,
        is_custom=is_custom,
        created_by=int(user["id"]),
    )

    return {"ok": True, "avatar_url": avatar_url}


@app.post(
    "/guilds/{guild_id}/personas/{persona_key}/avatar",
    summary="アバター画像アップロード",
    description="ローカル画像をアップロードし、アバターURLとして保存します。",
    tags=["編集"],
)
async def upload_avatar(
    request: Request,
    guild_id: int,
    persona_key: str,
    file: UploadFile = File(...),
    user: dict = Depends(get_user),
) -> dict:
    await require_member(guild_id, user["id"])

    if file.content_type not in ALLOWED_AVATAR_TYPES:
        raise HTTPException(status_code=400, detail="unsupported file type")

    data = await file.read()
    if len(data) > MAX_AVATAR_SIZE:
        raise HTTPException(status_code=413, detail="file too large")

    ext = ALLOWED_AVATAR_TYPES[file.content_type]
    filename = f"{persona_key}_{secrets.token_hex(8)}{ext}"
    target_dir = UPLOAD_DIR / str(guild_id)
    target_dir.mkdir(parents=True, exist_ok=True)
    file_path = target_dir / filename
    file_path.write_bytes(data)

    avatar_url = build_public_url(
        request,
        f"/static/uploads/{guild_id}/{filename}",
    )

    base = find_base_persona(persona_key)
    row = await db.fetchone(
        "SELECT display_name, avatar_url, is_custom, response_rate "
        "FROM guild_persona WHERE guild_id=? AND persona_key=?",
        (str(guild_id), persona_key),
    )

    display_name = (row.get("display_name") if row else None) or (
        base.display_name if base else persona_key
    )
    response_rate = row.get("response_rate") if row else None
    response_rate = response_rate if response_rate is not None else 1.0
    is_custom = bool(row.get("is_custom")) if row else False
    if row is None and base is None:
        is_custom = True

    await upsert_persona_record(
        guild_id=guild_id,
        persona_key=persona_key,
        display_name=display_name,
        avatar_url=avatar_url,
        response_rate=response_rate,
        is_custom=is_custom,
        created_by=int(user["id"]),
    )

    return {"ok": True, "avatar_url": avatar_url}


@app.delete(
    "/guilds/{guild_id}/personas/{persona_key}",
    summary="カスタムペルソナ削除",
    description="カスタムペルソナと関連するトリガー/返信を削除します。",
    tags=["編集"],
)
async def delete_persona(
    guild_id: int,
    persona_key: str,
    user: dict = Depends(get_user),
) -> dict:
    await require_member(guild_id, user["id"])
    base = find_base_persona(persona_key)
    row = await db.fetchone(
        "SELECT is_custom FROM guild_persona WHERE guild_id=? AND persona_key=?",
        (str(guild_id), persona_key),
    )

    if base and (row is None or int(row.get("is_custom") or 0) != 1):
        raise HTTPException(status_code=400, detail="base persona cannot be deleted")

    await db.execute(
        "DELETE FROM guild_persona_trigger WHERE guild_id=? AND persona_key=?",
        (str(guild_id), persona_key),
    )
    await db.execute(
        "DELETE FROM guild_persona_reply WHERE guild_id=? AND persona_key=?",
        (str(guild_id), persona_key),
    )
    await db.execute(
        "DELETE FROM guild_persona WHERE guild_id=? AND persona_key=?",
        (str(guild_id), persona_key),
    )

    target_dir = UPLOAD_DIR / str(guild_id)
    if target_dir.exists():
        for path in target_dir.glob(f"{persona_key}_*"):
            try:
                path.unlink()
            except OSError:
                pass

    return {"ok": True}


@app.get(
    "/guilds/{guild_id}/personas/{persona_key}/triggers",
    summary="トリガー一覧取得",
    tags=["参照"],
)
async def list_triggers(
    guild_id: int,
    persona_key: str,
    user: dict = Depends(get_user),
) -> dict:
    await require_member(guild_id, user["id"])

    triggers = []
    base = find_base_persona(persona_key)
    if base:
        for alias in base.aliases:
            triggers.append(
                {
                    "id": None,
                    "trigger": alias,
                    "weight": 1,
                    "enabled": True,
                    "source": "base",
                    "editable": False,
                }
            )

    rows = await db.fetchall(
        "SELECT id, trigger, weight, enabled FROM guild_persona_trigger "
        "WHERE guild_id=? AND persona_key=?",
        (str(guild_id), persona_key),
    )
    for row in rows:
        triggers.append(
            {
                "id": row["id"],
                "trigger": row["trigger"],
                "weight": row["weight"],
                "enabled": bool(row["enabled"]),
                "source": "guild",
                "editable": True,
            }
        )

    return {"triggers": triggers}


@app.get(
    "/guilds/{guild_id}/personas/{persona_key}/replies",
    summary="返信一覧取得",
    tags=["参照"],
)
async def list_replies(
    guild_id: int,
    persona_key: str,
    user: dict = Depends(get_user),
) -> dict:
    await require_member(guild_id, user["id"])

    replies = []
    base = find_base_persona(persona_key)
    if base:
        for reply in base.replies:
            replies.append(
                {
                    "id": None,
                    "content": reply,
                    "media_url": None,
                    "media_type": None,
                    "weight": 1,
                    "enabled": True,
                    "source": "base",
                    "editable": False,
                }
            )

    rows = await db.fetchall(
        "SELECT id, content, media_url, media_type, weight, enabled "
        "FROM guild_persona_reply WHERE guild_id=? AND persona_key=?",
        (str(guild_id), persona_key),
    )
    for row in rows:
        replies.append(
            {
                "id": row["id"],
                "content": row.get("content"),
                "media_url": row.get("media_url"),
                "media_type": row.get("media_type"),
                "weight": row.get("weight"),
                "enabled": bool(row.get("enabled")),
                "source": "guild",
                "editable": True,
            }
        )

    return {"replies": replies}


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


@app.patch(
    "/guilds/{guild_id}/personas/{persona_key}/triggers/{trigger_id}",
    summary="トリガー更新",
    tags=["編集"],
)
async def update_trigger(
    guild_id: int,
    persona_key: str,
    trigger_id: int,
    payload: TriggerUpdate,
    user: dict = Depends(get_user),
) -> dict:
    await require_member(guild_id, user["id"])
    row = await db.fetchone(
        "SELECT id FROM guild_persona_trigger WHERE id=? AND guild_id=? AND persona_key=?",
        (trigger_id, str(guild_id), persona_key),
    )
    if not row:
        raise HTTPException(status_code=404, detail="trigger not found")

    fields = []
    params = []
    if payload.trigger is not None:
        fields.append("trigger=?")
        params.append(payload.trigger)
    if payload.weight is not None:
        fields.append("weight=?")
        params.append(payload.weight)
    if payload.enabled is not None:
        fields.append("enabled=?")
        params.append(1 if payload.enabled else 0)

    if not fields:
        raise HTTPException(status_code=400, detail="no changes")

    params.extend([trigger_id, str(guild_id), persona_key])
    sql = (
        "UPDATE guild_persona_trigger SET " + ", ".join(fields)
        + " WHERE id=? AND guild_id=? AND persona_key=?"
    )
    await db.execute(sql, params)
    return {"ok": True}


@app.delete(
    "/guilds/{guild_id}/personas/{persona_key}/triggers/{trigger_id}",
    summary="トリガー削除",
    tags=["編集"],
)
async def delete_trigger(
    guild_id: int,
    persona_key: str,
    trigger_id: int,
    user: dict = Depends(get_user),
) -> dict:
    await require_member(guild_id, user["id"])
    row = await db.fetchone(
        "SELECT id FROM guild_persona_trigger WHERE id=? AND guild_id=? AND persona_key=?",
        (trigger_id, str(guild_id), persona_key),
    )
    if not row:
        raise HTTPException(status_code=404, detail="trigger not found")

    await db.execute(
        "DELETE FROM guild_persona_trigger WHERE id=? AND guild_id=? AND persona_key=?",
        (trigger_id, str(guild_id), persona_key),
    )
    return {"ok": True}


@app.patch(
    "/guilds/{guild_id}/personas/{persona_key}/replies/{reply_id}",
    summary="返信更新",
    tags=["編集"],
)
async def update_reply(
    guild_id: int,
    persona_key: str,
    reply_id: int,
    payload: ReplyUpdate,
    user: dict = Depends(get_user),
) -> dict:
    await require_member(guild_id, user["id"])
    row = await db.fetchone(
        "SELECT id FROM guild_persona_reply WHERE id=? AND guild_id=? AND persona_key=?",
        (reply_id, str(guild_id), persona_key),
    )
    if not row:
        raise HTTPException(status_code=404, detail="reply not found")

    fields = []
    params = []
    if payload.content is not None:
        fields.append("content=?")
        params.append(payload.content)
    if payload.media_url is not None:
        fields.append("media_url=?")
        params.append(str(payload.media_url))
    if payload.media_type is not None:
        fields.append("media_type=?")
        params.append(payload.media_type)
    if payload.weight is not None:
        fields.append("weight=?")
        params.append(payload.weight)
    if payload.enabled is not None:
        fields.append("enabled=?")
        params.append(1 if payload.enabled else 0)

    if not fields:
        raise HTTPException(status_code=400, detail="no changes")

    params.extend([reply_id, str(guild_id), persona_key])
    sql = (
        "UPDATE guild_persona_reply SET " + ", ".join(fields)
        + " WHERE id=? AND guild_id=? AND persona_key=?"
    )
    await db.execute(sql, params)
    return {"ok": True}


@app.delete(
    "/guilds/{guild_id}/personas/{persona_key}/replies/{reply_id}",
    summary="返信削除",
    tags=["編集"],
)
async def delete_reply(
    guild_id: int,
    persona_key: str,
    reply_id: int,
    user: dict = Depends(get_user),
) -> dict:
    await require_member(guild_id, user["id"])
    row = await db.fetchone(
        "SELECT id FROM guild_persona_reply WHERE id=? AND guild_id=? AND persona_key=?",
        (reply_id, str(guild_id), persona_key),
    )
    if not row:
        raise HTTPException(status_code=404, detail="reply not found")

    await db.execute(
        "DELETE FROM guild_persona_reply WHERE id=? AND guild_id=? AND persona_key=?",
        (reply_id, str(guild_id), persona_key),
    )
    return {"ok": True}
