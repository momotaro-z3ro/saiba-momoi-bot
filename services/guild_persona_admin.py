from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from infra.db import Database


@dataclass
class PersonaCreation:
    persona_key: str
    display_name: str
    avatar_url: Optional[str]
    response_rate: float = 1.0


class GuildPersonaAdmin:
    def __init__(self, db: Database):
        self._db = db

    async def upsert_persona(
        self,
        guild_id: int,
        persona: PersonaCreation,
        created_by: Optional[int] = None,
        is_custom: bool = True,
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        await self._db.execute(
            ""
            "INSERT OR REPLACE INTO guild_persona "
            "(guild_id, persona_key, display_name, avatar_url, is_custom, response_rate, created_by, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
            "",
            (
                str(guild_id),
                persona.persona_key,
                persona.display_name,
                persona.avatar_url,
                1 if is_custom else 0,
                float(persona.response_rate),
                str(created_by) if created_by is not None else None,
                now,
            ),
        )

    async def add_trigger(
        self,
        guild_id: int,
        persona_key: str,
        trigger: str,
        weight: int = 1,
        created_by: Optional[int] = None,
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        await self._db.execute(
            ""
            "INSERT INTO guild_persona_trigger "
            "(guild_id, persona_key, trigger, weight, enabled, created_by, created_at) "
            "VALUES (?, ?, ?, ?, 1, ?, ?)"
            "",
            (
                str(guild_id),
                persona_key,
                trigger,
                max(1, int(weight)),
                str(created_by) if created_by is not None else None,
                now,
            ),
        )

    async def add_reply(
        self,
        guild_id: int,
        persona_key: str,
        content: Optional[str],
        media_url: Optional[str],
        media_type: Optional[str],
        weight: int = 1,
        created_by: Optional[int] = None,
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        await self._db.execute(
            ""
            "INSERT INTO guild_persona_reply "
            "(guild_id, persona_key, content, media_url, media_type, weight, enabled, created_by, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)"
            "",
            (
                str(guild_id),
                persona_key,
                content,
                media_url,
                media_type,
                max(1, int(weight)),
                str(created_by) if created_by is not None else None,
                now,
            ),
        )

    async def set_response_rate(
        self,
        guild_id: int,
        persona_key: str,
        response_rate: float,
        created_by: Optional[int] = None,
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        await self._db.execute(
            ""
            "INSERT OR REPLACE INTO guild_persona "
            "(guild_id, persona_key, display_name, avatar_url, is_custom, response_rate, created_by, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
            "",
            (
                str(guild_id),
                persona_key,
                persona_key,
                None,
                0,
                float(response_rate),
                str(created_by) if created_by is not None else None,
                now,
            ),
        )
