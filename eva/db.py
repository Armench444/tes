"""Простое хранилище на SQLite."""
from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path

from eva.config import DB_PATH, DATA_DIR

_lock = threading.Lock()


def _connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db() -> None:
    """Создать таблицы если не существуют."""
    conn = _connect()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS missions (
            id TEXT PRIMARY KEY,
            task TEXT NOT NULL,
            state TEXT NOT NULL DEFAULT 'pending',
            context TEXT DEFAULT '{}',
            result TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS agents (
            id TEXT PRIMARY KEY,
            mission_id TEXT NOT NULL REFERENCES missions(id),
            role TEXT NOT NULL,
            agent_type TEXT NOT NULL,
            state TEXT NOT NULL DEFAULT 'created',
            config TEXT DEFAULT '{}',
            result TEXT,
            workspace_path TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS agent_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            agent_id TEXT NOT NULL REFERENCES agents(id),
            direction TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
    """)
    conn.commit()
    conn.close()


def execute(sql: str, params: tuple = ()) -> list[sqlite3.Row]:
    with _lock:
        conn = _connect()
        try:
            cur = conn.execute(sql, params)
            rows = cur.fetchall()
            conn.commit()
            return rows
        finally:
            conn.close()


def insert(sql: str, params: tuple = ()) -> str | int:
    with _lock:
        conn = _connect()
        try:
            cur = conn.execute(sql, params)
            conn.commit()
            return cur.lastrowid
        finally:
            conn.close()


def one(sql: str, params: tuple = ()) -> sqlite3.Row | None:
    rows = execute(sql, params)
    return rows[0] if rows else None


def save_json(table: str, id_val: str, field: str, data: dict | list) -> None:
    execute(
        f"UPDATE {table} SET {field} = ?, updated_at = datetime('now') WHERE id = ?",
        (json.dumps(data, ensure_ascii=False), id_val),
    )
