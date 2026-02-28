import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, Optional, Tuple

from infra.db import Database


@dataclass
class BondUpdate:
    bond: int
    level: int
    leveled_up: bool
    delta: int


class CooldownStore:
    def __init__(self):
        self._last: Dict[Tuple[int, str, str, Optional[int]], float] = {}

    def allow(self, key: Tuple[int, str, str, Optional[int]], now_ts: float, cooldown: int) -> bool:
        last = self._last.get(key)
        if last is not None and now_ts - last < cooldown:
            return False
        self._last[key] = now_ts
        return True


class BondService:
    def __init__(
        self,
        db: Database,
        deltas: Dict[str, int],
        cooldowns: Dict[str, int],
        level_step: int = 10,
        cooldown_store: Optional[CooldownStore] = None,
    ):
        self._db = db
        self._deltas = deltas
        self._cooldowns = cooldowns
        self._level_step = max(1, level_step)
        self._cooldowns_store = cooldown_store or CooldownStore()

    def level_for_bond(self, bond: int) -> int:
        return bond // self._level_step + 1

    async def apply_event(
        self,
        user_id: int,
        character: str,
        event_type: str,
        channel_id: Optional[int] = None,
    ) -> Optional[BondUpdate]:
        if event_type not in self._deltas:
            return None

        cooldown = self._cooldowns.get(event_type, 0)
        now_ts = time.monotonic()
        key = (user_id, character, event_type, channel_id)
        if cooldown and not self._cooldowns_store.allow(key, now_ts, cooldown):
            return None

        delta = self._deltas[event_type]
        row = await self._db.fetchone(
            "SELECT bond, level FROM bond WHERE user_id=? AND character=?",
            (str(user_id), character),
        )
        old_bond = int(row["bond"]) if row else 0
        old_level = int(row["level"]) if row else self.level_for_bond(0)

        new_bond = max(0, old_bond + delta)
        new_level = self.level_for_bond(new_bond)
        now = datetime.now(timezone.utc).isoformat()

        if row:
            await self._db.execute(
                "UPDATE bond SET bond=?, level=?, updated_at=? WHERE user_id=? AND character=?",
                (new_bond, new_level, now, str(user_id), character),
            )
        else:
            await self._db.execute(
                "INSERT INTO bond (user_id, character, bond, level, updated_at) VALUES (?, ?, ?, ?, ?)",
                (str(user_id), character, new_bond, new_level, now),
            )

        await self._db.execute(
            "INSERT INTO bond_event (user_id, character, event_type, delta, created_at) VALUES (?, ?, ?, ?, ?)",
            (str(user_id), character, event_type, delta, now),
        )

        return BondUpdate(
            bond=new_bond,
            level=new_level,
            leveled_up=new_level > old_level,
            delta=delta,
        )
