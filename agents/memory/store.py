"""
Cross-session SQLite memory store.

All 4 memory types — observations, preferences, patterns, team_dynamics —
live in a single SQLite DB at workspace/.agent_memory.db (gitignored).

This is an async store built on aiosqlite, designed to be initialized once
at app startup and shared across all agent runs.

Usage:
    from agents.memory.store import MemoryStore
    store = MemoryStore(Path("workspace/.agent_memory.db"))
    await store.initialize()

    await store.add_observation(
        user_id="your-username",
        content="TC-001 fails at step 5 when the config value is missing",
        test_id="TC-001",
        system="staging",
        context_tags=["TC-001", "step-5", "config"],
    )

    prefs = await store.get_preferences("your-username")
    # → {"workflow": {"default_env": "staging"}, ...}
"""
from __future__ import annotations

import json
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Any

try:
    import aiosqlite
    _AIOSQLITE_AVAILABLE = True
except ImportError:
    _AIOSQLITE_AVAILABLE = False


_SCHEMA_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS users (
    user_id     TEXT PRIMARY KEY,
    name        TEXT,
    team        TEXT,
    created_at  TEXT DEFAULT (datetime('now')),
    last_seen   TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS observations (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      TEXT NOT NULL REFERENCES users(user_id),
    test_id      TEXT,
    skill_name   TEXT,
    system       TEXT,
    content      TEXT NOT NULL,
    confidence   REAL DEFAULT 1.0,
    context_tags TEXT DEFAULT '[]',
    created_at   TEXT DEFAULT (datetime('now')),
    session_id   TEXT
);

CREATE TABLE IF NOT EXISTS preferences (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     TEXT NOT NULL REFERENCES users(user_id),
    category    TEXT NOT NULL,
    key         TEXT NOT NULL,
    value       TEXT NOT NULL,
    source      TEXT DEFAULT 'inferred',
    created_at  TEXT DEFAULT (datetime('now')),
    updated_at  TEXT DEFAULT (datetime('now')),
    UNIQUE(user_id, category, key)
);

CREATE TABLE IF NOT EXISTS patterns (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      TEXT NOT NULL REFERENCES users(user_id),
    pattern_type TEXT NOT NULL,
    description  TEXT NOT NULL,
    skills       TEXT DEFAULT '[]',
    trigger      TEXT,
    frequency    INTEGER DEFAULT 1,
    last_seen    TEXT,
    created_at   TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS team_dynamics (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     TEXT NOT NULL REFERENCES users(user_id),
    team        TEXT NOT NULL,
    observation TEXT NOT NULL,
    category    TEXT,
    confidence  REAL DEFAULT 0.7,
    created_at  TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS memory_write_log (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      TEXT,
    table_name   TEXT,
    content_hash TEXT,
    was_blocked  INTEGER DEFAULT 0,
    block_reason TEXT,
    created_at   TEXT DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_obs_user    ON observations(user_id);
CREATE INDEX IF NOT EXISTS idx_obs_test    ON observations(test_id);
CREATE INDEX IF NOT EXISTS idx_obs_skill   ON observations(skill_name);
CREATE INDEX IF NOT EXISTS idx_obs_system  ON observations(system);
CREATE INDEX IF NOT EXISTS idx_pref_user   ON preferences(user_id, category);
CREATE INDEX IF NOT EXISTS idx_pat_user    ON patterns(user_id);
CREATE INDEX IF NOT EXISTS idx_team_team   ON team_dynamics(team);
"""


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _content_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


class MemoryStore:
    """
    Async SQLite-backed cross-session memory store.
    Single instance shared by all agent runs — initialized at app startup.
    Gracefully degrades if aiosqlite is not installed (returns empty results).
    """

    def __init__(self, db_path: Path) -> None:
        self.db_path = str(db_path)
        self._available = _AIOSQLITE_AVAILABLE

    async def initialize(self) -> None:
        if not self._available:
            return
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        async with aiosqlite.connect(self.db_path) as db:
            await db.executescript(_SCHEMA_SQL)
            await db.commit()

    # ------------------------------------------------------------------
    # User management
    # ------------------------------------------------------------------

    async def upsert_user(self, user_id: str, name: str = "", team: str = "") -> None:
        if not self._available:
            return
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO users(user_id, name, team, last_seen)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    name=excluded.name, team=excluded.team, last_seen=excluded.last_seen
                """,
                (user_id, name, team, _now_iso()),
            )
            await db.commit()

    # ------------------------------------------------------------------
    # Observations
    # ------------------------------------------------------------------

    async def add_observation(
        self,
        user_id: str,
        content: str,
        test_id: Optional[str] = None,
        skill_name: Optional[str] = None,
        system: Optional[str] = None,
        context_tags: Optional[list[str]] = None,
        confidence: float = 1.0,
        session_id: Optional[str] = None,
    ) -> int:
        if not self._available:
            return -1
        await self._ensure_user(user_id)
        async with aiosqlite.connect(self.db_path) as db:
            cur = await db.execute(
                """
                INSERT INTO observations
                    (user_id, test_id, skill_name, system, content,
                     confidence, context_tags, session_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id, test_id, skill_name, system, content,
                    confidence, json.dumps(context_tags or []), session_id,
                ),
            )
            await db.commit()
            return cur.lastrowid or -1

    async def get_relevant_observations(
        self,
        user_id: str,
        query_tags: list[str],
        limit: int = 10,
        include_team: bool = False,
        team: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        if not self._available:
            return []
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            if include_team and team:
                # Also fetch observations from other team members
                cur = await db.execute(
                    """
                    SELECT o.*, u.team FROM observations o
                    JOIN users u ON o.user_id = u.user_id
                    WHERE (o.user_id = ? OR u.team = ?)
                    ORDER BY o.created_at DESC LIMIT ?
                    """,
                    (user_id, team, limit * 3),
                )
            else:
                cur = await db.execute(
                    "SELECT * FROM observations WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                    (user_id, limit * 3),
                )
            rows = await cur.fetchall()

        results = []
        for row in rows:
            row_dict = dict(row)
            try:
                tags = json.loads(row_dict.get("context_tags") or "[]")
            except Exception:
                tags = []
            row_dict["context_tags"] = tags
            # Score: tag overlap × 2 + recency decay × confidence
            score = self._score_observation(row_dict, query_tags)
            row_dict["_score"] = score
            results.append(row_dict)

        results.sort(key=lambda r: r["_score"], reverse=True)
        return results[:limit]

    # ------------------------------------------------------------------
    # Preferences
    # ------------------------------------------------------------------

    async def set_preference(
        self,
        user_id: str,
        category: str,
        key: str,
        value: str,
        source: str = "inferred",
    ) -> None:
        if not self._available:
            return
        await self._ensure_user(user_id)
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO preferences(user_id, category, key, value, source, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id, category, key) DO UPDATE SET
                    value=excluded.value, source=excluded.source, updated_at=excluded.updated_at
                """,
                (user_id, category, key, value, source, _now_iso()),
            )
            await db.commit()

    async def get_preferences(self, user_id: str) -> dict[str, dict[str, str]]:
        if not self._available:
            return {}
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                "SELECT category, key, value FROM preferences WHERE user_id = ?",
                (user_id,),
            )
            rows = await cur.fetchall()
        result: dict[str, dict[str, str]] = {}
        for row in rows:
            cat = row["category"]
            if cat not in result:
                result[cat] = {}
            result[cat][row["key"]] = row["value"]
        return result

    # ------------------------------------------------------------------
    # Patterns
    # ------------------------------------------------------------------

    async def add_or_increment_pattern(
        self,
        user_id: str,
        pattern_type: str,
        description: str,
        skills: Optional[list[str]] = None,
        trigger: Optional[str] = None,
    ) -> None:
        if not self._available:
            return
        await self._ensure_user(user_id)
        async with aiosqlite.connect(self.db_path) as db:
            cur = await db.execute(
                "SELECT id, frequency FROM patterns WHERE user_id=? AND description=?",
                (user_id, description),
            )
            existing = await cur.fetchone()
            if existing:
                await db.execute(
                    "UPDATE patterns SET frequency=frequency+1, last_seen=? WHERE id=?",
                    (_now_iso(), existing[0]),
                )
            else:
                await db.execute(
                    """
                    INSERT INTO patterns
                        (user_id, pattern_type, description, skills, trigger, last_seen)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (user_id, pattern_type, description,
                     json.dumps(skills or []), trigger, _now_iso()),
                )
            await db.commit()

    async def get_patterns(
        self,
        user_id: str,
        pattern_type: Optional[str] = None,
        min_frequency: int = 1,
    ) -> list[dict[str, Any]]:
        if not self._available:
            return []
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            if pattern_type:
                cur = await db.execute(
                    """SELECT * FROM patterns WHERE user_id=? AND pattern_type=?
                       AND frequency>=? ORDER BY frequency DESC""",
                    (user_id, pattern_type, min_frequency),
                )
            else:
                cur = await db.execute(
                    "SELECT * FROM patterns WHERE user_id=? AND frequency>=? ORDER BY frequency DESC",
                    (user_id, min_frequency),
                )
            rows = await cur.fetchall()
        result = []
        for row in rows:
            d = dict(row)
            try:
                d["skills"] = json.loads(d.get("skills") or "[]")
            except Exception:
                d["skills"] = []
            result.append(d)
        return result

    # ------------------------------------------------------------------
    # Team dynamics
    # ------------------------------------------------------------------

    async def add_team_dynamics(
        self,
        user_id: str,
        team: str,
        observation: str,
        category: Optional[str] = None,
        confidence: float = 0.7,
    ) -> None:
        if not self._available:
            return
        await self._ensure_user(user_id)
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO team_dynamics(user_id, team, observation, category, confidence)
                VALUES (?, ?, ?, ?, ?)
                """,
                (user_id, team, observation, category, confidence),
            )
            await db.commit()

    async def get_team_dynamics(
        self, team: str, limit: int = 10
    ) -> list[dict[str, Any]]:
        if not self._available:
            return []
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute(
                "SELECT * FROM team_dynamics WHERE team=? ORDER BY created_at DESC LIMIT ?",
                (team, limit),
            )
            rows = await cur.fetchall()
        return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # Write log (security)
    # ------------------------------------------------------------------

    async def log_memory_write_attempt(
        self,
        user_id: str,
        table_name: str,
        content: str,
        was_blocked: bool,
        block_reason: str = "",
    ) -> None:
        if not self._available:
            return
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO memory_write_log
                    (user_id, table_name, content_hash, was_blocked, block_reason)
                VALUES (?, ?, ?, ?, ?)
                """,
                (user_id, table_name, _content_hash(content),
                 1 if was_blocked else 0, block_reason),
            )
            await db.commit()

    # ------------------------------------------------------------------
    # Bulk export (for /api/memory/{user_id} endpoint)
    # ------------------------------------------------------------------

    async def export_user_memory(self, user_id: str) -> dict[str, Any]:
        prefs = await self.get_preferences(user_id)
        obs   = await self.get_relevant_observations(user_id, [], limit=50)
        pats  = await self.get_patterns(user_id)
        return {
            "user_id":     user_id,
            "preferences": prefs,
            "observations": [
                {k: v for k, v in o.items() if not k.startswith("_")} for o in obs
            ],
            "patterns": pats,
        }

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _ensure_user(self, user_id: str) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT OR IGNORE INTO users(user_id, last_seen)
                VALUES (?, ?)
                """,
                (user_id, _now_iso()),
            )
            await db.execute(
                "UPDATE users SET last_seen=? WHERE user_id=?",
                (_now_iso(), user_id),
            )
            await db.commit()

    @staticmethod
    def _score_observation(obs: dict, query_tags: list[str]) -> float:
        obs_tags = obs.get("context_tags") or []
        if isinstance(obs_tags, str):
            try:
                obs_tags = json.loads(obs_tags)
            except Exception:
                obs_tags = []

        tag_overlap = len(set(t.lower() for t in obs_tags) & set(t.lower() for t in query_tags))

        # Recency: days since created_at
        try:
            created = datetime.fromisoformat(obs.get("created_at", "").replace("Z", "+00:00"))
            days_old = (datetime.now(timezone.utc) - created).days
        except Exception:
            days_old = 30
        recency = 1.0 / (days_old + 1)

        confidence = float(obs.get("confidence", 1.0))
        return (tag_overlap * 2) + (recency * confidence)
