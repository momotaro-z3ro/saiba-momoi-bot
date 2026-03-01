import os
from domain.persona import Persona

BOT_WEBHOOK_NAME = "persona-bot"
DATABASE_PATH = os.getenv("DATABASE_PATH", "data/bot.sqlite3")
WEB_DASHBOARD_URL = os.getenv(
    "WEB_DASHBOARD_URL",
    "http://localhost:8000/dashboard/discord/user",
)

PERSONA_CACHE_TTL_SECONDS = int(os.getenv("PERSONA_CACHE_TTL_SECONDS", "30"))

PERSONAS = [
    Persona(
        key="momoi",
        display_name="Momoi",
        avatar_url=None,
        aliases=("momoi",),
        replies=("Hello, I'm Momoi.", "Momoi here."),
    ),
    Persona(
        key="arisu",
        display_name="Alice",
        avatar_url=None,
        aliases=("arisu", "alice", "tendou"),
        replies=("Hello, I'm Alice.",),
    ),
    Persona(
        key="midori",
        display_name="Midori",
        avatar_url=None,
        aliases=("midori",),
        replies=("Hello, I'm Midori.",),
    ),
]

DEFAULT_PERSONA_KEY = None

BOND_EVENT_DELTAS = {"message": 1}
BOND_EVENT_COOLDOWNS = {"message": 60}
BOND_LEVEL_STEP = 10
