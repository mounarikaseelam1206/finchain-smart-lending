"""SQLite database initialization and connection utilities."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from blockchain.ledger import ensure_genesis_block

DATABASE_DIR = Path(__file__).resolve().parent
SCHEMA_PATH = DATABASE_DIR / "schema.sql"
DEFAULT_DB_PATH = DATABASE_DIR / "finchain.db"


def get_connection(db_path: Path | str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(db_path: Path | str = DEFAULT_DB_PATH) -> Path:
    db_file = Path(db_path)
    db_file.parent.mkdir(parents=True, exist_ok=True)
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    conn = get_connection(db_file)
    try:
        conn.executescript(schema_sql)
        ensure_genesis_block(conn)
    finally:
        conn.close()
    return db_file


def log_audit(
    conn: sqlite3.Connection,
    user_id: Optional[int],
    user_role: str,
    action: str,
    resource_type: str,
    resource_id: str | int = "",
    details: Optional[Dict[str, Any]] = None,
    status: str = "success",
) -> None:
    now = datetime.now(timezone.utc).isoformat()
    conn.execute(
        """
        INSERT INTO audit_logs (user_id, user_role, action, resource_type, resource_id, details_json, status, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            user_id,
            user_role,
            action,
            resource_type,
            str(resource_id),
            json.dumps(details or {}, ensure_ascii=False),
            status,
            now,
        ),
    )
    conn.commit()
