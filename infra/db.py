import asyncio
import os
import sqlite3
from typing import Any, Iterable, List, Optional


class Database:
    def __init__(self, path: str):
        self._path = path
        self._conn: Optional[sqlite3.Connection] = None
        self._lock = asyncio.Lock()

    async def connect(self) -> None:
        dirname = os.path.dirname(self._path)
        if dirname:
            os.makedirs(dirname, exist_ok=True)
        self._conn = sqlite3.connect(self._path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.execute("PRAGMA foreign_keys=ON;")

    async def close(self) -> None:
        if not self._conn:
            return
        async with self._lock:
            conn = self._conn
            self._conn = None
            await asyncio.to_thread(conn.close)

    async def init_schema(self) -> None:
        if not self._conn:
            raise RuntimeError("Database not connected")
        async with self._lock:
            def _init() -> None:
                self._conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS bond (
                        user_id TEXT NOT NULL,
                        character TEXT NOT NULL,
                        bond INTEGER NOT NULL,
                        level INTEGER NOT NULL,
                        updated_at TEXT NOT NULL,
                        PRIMARY KEY (user_id, character)
                    );

                    CREATE TABLE IF NOT EXISTS bond_event (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id TEXT NOT NULL,
                        character TEXT NOT NULL,
                        event_type TEXT NOT NULL,
                        delta INTEGER NOT NULL,
                        created_at TEXT NOT NULL
                    );

                    CREATE INDEX IF NOT EXISTS idx_bond_event_user_character
                        ON bond_event (user_id, character);

                    CREATE TABLE IF NOT EXISTS guild_persona (
                        guild_id TEXT NOT NULL,
                        persona_key TEXT NOT NULL,
                        display_name TEXT NOT NULL,
                        avatar_url TEXT,
                        is_custom INTEGER NOT NULL DEFAULT 0,
                        response_rate REAL NOT NULL DEFAULT 1.0,
                        created_by TEXT,
                        created_at TEXT NOT NULL,
                        PRIMARY KEY (guild_id, persona_key)
                    );

                    CREATE TABLE IF NOT EXISTS guild_persona_trigger (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id TEXT NOT NULL,
                        persona_key TEXT NOT NULL,
                        trigger TEXT NOT NULL,
                        weight INTEGER NOT NULL DEFAULT 1,
                        enabled INTEGER NOT NULL DEFAULT 1,
                        created_by TEXT,
                        created_at TEXT NOT NULL
                    );

                    CREATE INDEX IF NOT EXISTS idx_guild_persona_trigger_lookup
                        ON guild_persona_trigger (guild_id, persona_key, enabled);

                    CREATE TABLE IF NOT EXISTS guild_persona_reply (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        guild_id TEXT NOT NULL,
                        persona_key TEXT NOT NULL,
                        content TEXT,
                        media_url TEXT,
                        media_type TEXT,
                        weight INTEGER NOT NULL DEFAULT 1,
                        enabled INTEGER NOT NULL DEFAULT 1,
                        created_by TEXT,
                        created_at TEXT NOT NULL
                    );

                    CREATE INDEX IF NOT EXISTS idx_guild_persona_reply_lookup
                        ON guild_persona_reply (guild_id, persona_key, enabled);
                    """
                )
                self._conn.commit()
            await asyncio.to_thread(_init)

    async def execute(self, sql: str, params: Iterable[Any] = ()) -> None:
        if not self._conn:
            raise RuntimeError("Database not connected")
        async with self._lock:
            def _exec() -> None:
                self._conn.execute(sql, tuple(params))
                self._conn.commit()
            await asyncio.to_thread(_exec)

    async def fetchone(self, sql: str, params: Iterable[Any] = ()) -> Optional[dict]:
        if not self._conn:
            raise RuntimeError("Database not connected")
        async with self._lock:
            def _exec() -> Optional[dict]:
                cur = self._conn.execute(sql, tuple(params))
                row = cur.fetchone()
                return dict(row) if row else None
            return await asyncio.to_thread(_exec)

    async def fetchall(self, sql: str, params: Iterable[Any] = ()) -> List[dict]:
        if not self._conn:
            raise RuntimeError("Database not connected")
        async with self._lock:
            def _exec() -> List[dict]:
                cur = self._conn.execute(sql, tuple(params))
                rows = cur.fetchall()
                return [dict(row) for row in rows]
            return await asyncio.to_thread(_exec)
