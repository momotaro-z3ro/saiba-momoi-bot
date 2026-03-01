import random
import time
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Tuple

from domain.persona import Persona
from infra.db import Database


@dataclass(frozen=True)
class Trigger:
    text: str
    weight: int = 1


@dataclass(frozen=True)
class Reply:
    content: Optional[str]
    media_url: Optional[str]
    media_type: Optional[str]
    weight: int = 1


@dataclass(frozen=True)
class ResolvedPersona:
    key: str
    display_name: str
    avatar_url: Optional[str]
    triggers: Tuple[Trigger, ...]
    replies: Tuple[Reply, ...]
    response_rate: float
    is_custom: bool


@dataclass
class GuildCache:
    loaded_at: float
    personas: Dict[str, ResolvedPersona]


class PersonaService:
    def __init__(
        self,
        personas: Iterable[Persona],
        db: Database,
        default_key: Optional[str] = None,
        cache_ttl_seconds: int = 30,
    ):
        self._base = list(personas)
        self._base_by_key = {p.key: p for p in self._base}
        self._default_key = default_key
        self._db = db
        self._cache_ttl = max(1, cache_ttl_seconds)
        self._cache: Dict[int, GuildCache] = {}

    async def _load_guild(self, guild_id: int) -> Dict[str, ResolvedPersona]:
        base_personas: Dict[str, ResolvedPersona] = {}
        for base in self._base:
            base_personas[base.key] = ResolvedPersona(
                key=base.key,
                display_name=base.display_name,
                avatar_url=base.avatar_url,
                triggers=tuple(Trigger(text=alias, weight=1) for alias in base.aliases),
                replies=tuple(
                    Reply(content=reply, media_url=None, media_type=None, weight=1)
                    for reply in base.replies
                ),
                response_rate=1.0,
                is_custom=False,
            )

        rows = await self._db.fetchall(
            "SELECT persona_key, display_name, avatar_url, is_custom, response_rate "
            "FROM guild_persona WHERE guild_id=?",
            (str(guild_id),),
        )
        for row in rows:
            key = row["persona_key"]
            response_rate = self._clamp_rate(row.get("response_rate"))
            if key in base_personas:
                current = base_personas[key]
                display_name = row.get("display_name") or current.display_name
                avatar_url = row.get("avatar_url") or current.avatar_url
                base_personas[key] = ResolvedPersona(
                    key=current.key,
                    display_name=display_name,
                    avatar_url=avatar_url,
                    triggers=current.triggers,
                    replies=current.replies,
                    response_rate=response_rate,
                    is_custom=False,
                )
                continue
            if int(row.get("is_custom") or 0) != 1:
                continue
            base_personas[key] = ResolvedPersona(
                key=key,
                display_name=row.get("display_name") or key,
                avatar_url=row.get("avatar_url"),
                triggers=(),
                replies=(),
                response_rate=response_rate,
                is_custom=True,
            )

        trigger_rows = await self._db.fetchall(
            "SELECT persona_key, trigger, weight FROM guild_persona_trigger "
            "WHERE guild_id=? AND enabled=1",
            (str(guild_id),),
        )
        for row in trigger_rows:
            key = row["persona_key"]
            persona = base_personas.get(key)
            if not persona:
                continue
            triggers = list(persona.triggers)
            triggers.append(
                Trigger(
                    text=row.get("trigger") or "",
                    weight=max(1, int(row.get("weight") or 1)),
                )
            )
            base_personas[key] = ResolvedPersona(
                key=persona.key,
                display_name=persona.display_name,
                avatar_url=persona.avatar_url,
                triggers=tuple(triggers),
                replies=persona.replies,
                response_rate=persona.response_rate,
                is_custom=persona.is_custom,
            )

        reply_rows = await self._db.fetchall(
            "SELECT persona_key, content, media_url, media_type, weight "
            "FROM guild_persona_reply WHERE guild_id=? AND enabled=1",
            (str(guild_id),),
        )
        for row in reply_rows:
            key = row["persona_key"]
            persona = base_personas.get(key)
            if not persona:
                continue
            replies = list(persona.replies)
            replies.append(
                Reply(
                    content=row.get("content"),
                    media_url=row.get("media_url"),
                    media_type=row.get("media_type"),
                    weight=max(1, int(row.get("weight") or 1)),
                )
            )
            base_personas[key] = ResolvedPersona(
                key=persona.key,
                display_name=persona.display_name,
                avatar_url=persona.avatar_url,
                triggers=persona.triggers,
                replies=tuple(replies),
                response_rate=persona.response_rate,
                is_custom=persona.is_custom,
            )

        return base_personas

    def _clamp_rate(self, value: Optional[float]) -> float:
        if value is None:
            return 1.0
        try:
            rate = float(value)
        except (TypeError, ValueError):
            return 1.0
        return max(0.0, min(1.0, rate))

    async def _get_cache(self, guild_id: int) -> Dict[str, ResolvedPersona]:
        now = time.monotonic()
        cached = self._cache.get(guild_id)
        if cached and now - cached.loaded_at < self._cache_ttl:
            return cached.personas

        personas = await self._load_guild(guild_id)
        self._cache[guild_id] = GuildCache(loaded_at=now, personas=personas)
        return personas

    async def match(self, guild_id: int, content: str) -> Optional[ResolvedPersona]:
        personas = await self._get_cache(guild_id)
        hay = content.lower()
        candidates: List[Tuple[int, ResolvedPersona]] = []
        for persona in personas.values():
            score = 0
            for trigger in persona.triggers:
                if trigger.text and trigger.text.lower() in hay:
                    score = max(score, trigger.weight)
            if score > 0:
                candidates.append((score, persona))

        if not candidates:
            if self._default_key and self._default_key in personas:
                return personas[self._default_key]
            return None

        candidates.sort(key=lambda item: item[0], reverse=True)
        top_score = candidates[0][0]
        top_personas = [p for score, p in candidates if score == top_score]
        persona = random.choice(top_personas)

        if persona.response_rate < 1.0 and random.random() > persona.response_rate:
            return None

        return persona

    async def get_by_key(self, guild_id: int, key: str) -> Optional[ResolvedPersona]:
        personas = await self._get_cache(guild_id)
        return personas.get(key)

    def pick_reply(self, persona: ResolvedPersona) -> Reply:
        if persona.replies:
            weights = [max(1, reply.weight) for reply in persona.replies]
            return random.choices(persona.replies, weights=weights, k=1)[0]
        return Reply(
            content=f"Hello, I'm {persona.display_name}.",
            media_url=None,
            media_type=None,
            weight=1,
        )

    def invalidate(self, guild_id: Optional[int] = None) -> None:
        if guild_id is None:
            self._cache.clear()
        else:
            self._cache.pop(guild_id, None)
