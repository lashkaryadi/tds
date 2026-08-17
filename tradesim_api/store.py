"""SQLite-backed storage for API keys and usage logging."""

from __future__ import annotations

import hashlib
import os
import sqlite3
from typing import Any, Optional

DB_PATH = os.getenv("TRADESIM_DB", "tradesim.db")


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS api_keys (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                key_hash TEXT NOT NULL UNIQUE,
                key_prefix TEXT NOT NULL,
                tier TEXT NOT NULL DEFAULT 'free',
                name TEXT,
                created_at TEXT NOT NULL,
                last_used_at TEXT,
                request_count INTEGER DEFAULT 0,
                is_active INTEGER DEFAULT 1
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS usage_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                key_hash TEXT NOT NULL,
                endpoint TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                latency_ms INTEGER,
                status_code INTEGER
            )
        """)


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def create_key(raw_key: str, tier: str, name: Optional[str] = None) -> int:
    init_db()
    key_hash = hash_key(raw_key)
    prefix = raw_key[:12] + "..."

    with _connect() as conn:
        cur = conn.execute(
            """INSERT INTO api_keys (key_hash, key_prefix, tier, name, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (key_hash, prefix, tier, name, datetime.utcnow().isoformat()),
        )
        return cur.lastrowid


def list_keys() -> list[dict[str, Any]]:
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            "SELECT id, name, tier, created_at, last_used_at FROM api_keys WHERE is_active=1 ORDER BY id"
        ).fetchall()
    return [dict(r) for r in rows]


def revoke_key(key_id: int) -> bool:
    init_db()
    with _connect() as conn:
        cur = conn.execute(
            "UPDATE api_keys SET is_active=0 WHERE id=?", (key_id,)
        )
        return cur.rowcount > 0


def verify_key(raw_key: str) -> Optional[dict[str, Any]]:
    init_db()
    key_hash = hash_key(raw_key)
    with _connect() as conn:
        row = conn.execute(
            "SELECT id, key_hash, tier, is_active FROM api_keys WHERE key_hash=?",
            (key_hash,),
        ).fetchone()
    if not row or not row["is_active"]:
        return None
    return {"id": row["id"], "key_hash": row["key_hash"], "tier": row["tier"]}


def log_usage(
    key_hash: str,
    endpoint: str,
    latency_ms: int,
    status_code: int,
) -> None:
    init_db()
    with _connect() as conn:
        conn.execute(
            """INSERT INTO usage_log (key_hash, endpoint, timestamp, latency_ms, status_code)
               VALUES (?, ?, ?, ?, ?)""",
            (key_hash, endpoint, datetime.utcnow().isoformat(), latency_ms, status_code),
        )
        conn.execute(
            "UPDATE api_keys SET last_used_at=?, request_count=request_count+1 WHERE key_hash=?",
            (datetime.utcnow().isoformat(), key_hash),
        )


def get_tier(key_hash: str) -> str:
    with _connect() as conn:
        row = conn.execute("SELECT tier FROM api_keys WHERE key_hash=?", (key_hash,)).fetchone()
    return row["tier"] if row else "free"


class SQLiteStore:
    """Convenience wrapper for CLI and direct usage."""

    def __init__(self):
        init_db()

    def _connect(self) -> sqlite3.Connection:
        return _connect()

    def create_key(self, raw_key: str, tier: str, name: Optional[str] = None) -> int:
        return create_key(raw_key, tier, name)

    def list_keys(self) -> list[dict[str, Any]]:
        return list_keys()

    def revoke_key(self, key_id: int) -> bool:
        return revoke_key(key_id)


def generate_api_key(tier: str = "free") -> str:
    """Generate and store a new API key."""
    import secrets
    raw = f"ts_{tier[:3]}_{secrets.token_urlsafe(24)}"
    create_key(raw, tier)
    return raw


from datetime import datetime