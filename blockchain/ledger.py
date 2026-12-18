"""Append-only SHA-256 hash-linked local ledger simulation.

NOTE: This module implements a local prototype simulation of a tamper-evident
hash-linked ledger persisted in SQLite. It is NOT a deployed public blockchain.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

SIMULATION_NOTICE = (
    "Local Prototype Simulation: Hash-linked append-only ledger persisted in SQLite "
    "(not a deployed public or mainnet blockchain)."
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def canonical_json(data: Any) -> str:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def compute_block_hash(
    block_index: int,
    timestamp: str,
    previous_hash: str,
    nonce: int,
    block_data_json: str,
) -> str:
    material = f"{block_index}|{timestamp}|{previous_hash}|{nonce}|{block_data_json}"
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def compute_tx_hash(
    block_index: int,
    timestamp: str,
    event_type: str,
    contract_action: str,
    status: str,
    application_id: Optional[int],
    actor_id: Optional[int],
    payload_json: str,
) -> str:
    material = (
        f"{block_index}|{timestamp}|{event_type}|{contract_action}|"
        f"{status}|{application_id}|{actor_id}|{payload_json}"
    )
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def ensure_genesis_block(conn: sqlite3.Connection) -> None:
    row = conn.execute("SELECT COUNT(*) AS cnt FROM blocks").fetchone()
    count = row["cnt"] if isinstance(row, sqlite3.Row) else row[0]
    if count > 0:
        return

    timestamp = utc_now_iso()
    previous_hash = "0" * 64
    block_data = {
        "event_type": "GENESIS",
        "contract_action": "INIT_LEDGER",
        "status": "confirmed",
        "simulation": True,
        "note": "FinChain Forge Prototype Genesis Block",
    }
    block_data_json = canonical_json(block_data)
    current_hash = compute_block_hash(0, timestamp, previous_hash, 0, block_data_json)

    conn.execute(
        """
        INSERT INTO blocks (block_index, timestamp, previous_hash, current_hash, nonce, block_data_json)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (0, timestamp, previous_hash, current_hash, 0, block_data_json),
    )
    conn.commit()


def append_event(
    conn: sqlite3.Connection,
    event_type: str,
    contract_action: str,
    status: str = "confirmed",
    application_id: Optional[int] = None,
    actor_id: Optional[int] = None,
    payload: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    ensure_genesis_block(conn)

    latest = conn.execute(
        "SELECT block_index, current_hash FROM blocks ORDER BY block_index DESC LIMIT 1"
    ).fetchone()
    if latest is None:
        raise RuntimeError("Genesis block missing from ledger.")

    next_index = int(latest["block_index"]) + 1
    previous_hash = str(latest["current_hash"])
    timestamp = utc_now_iso()
    payload_dict = payload or {}
    payload_json = canonical_json(payload_dict)

    tx_hash = compute_tx_hash(
        block_index=next_index,
        timestamp=timestamp,
        event_type=event_type,
        contract_action=contract_action,
        status=status,
        application_id=application_id,
        actor_id=actor_id,
        payload_json=payload_json,
    )

    block_data = {
        "tx_hash": tx_hash,
        "event_type": event_type,
        "contract_action": contract_action,
        "status": status,
        "application_id": application_id,
        "actor_id": actor_id,
        "payload": payload_dict,
    }
    block_data_json = canonical_json(block_data)
    current_hash = compute_block_hash(next_index, timestamp, previous_hash, 0, block_data_json)

    conn.execute(
        """
        INSERT INTO blocks (block_index, timestamp, previous_hash, current_hash, nonce, block_data_json)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (next_index, timestamp, previous_hash, current_hash, 0, block_data_json),
    )

    conn.execute(
        """
        INSERT INTO transactions (
            block_index, tx_hash, application_id, actor_id, event_type,
            contract_action, status, payload_json, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            next_index,
            tx_hash,
            application_id,
            actor_id,
            event_type,
            contract_action,
            status,
            payload_json,
            timestamp,
        ),
    )
    conn.commit()

    return {
        "block_index": next_index,
        "timestamp": timestamp,
        "previous_hash": previous_hash,
        "current_hash": current_hash,
        "tx_hash": tx_hash,
        "event_type": event_type,
        "contract_action": contract_action,
        "status": status,
        "application_id": application_id,
        "actor_id": actor_id,
        "payload": payload_dict,
    }


def verify_chain(conn: sqlite3.Connection) -> Dict[str, Any]:
    ensure_genesis_block(conn)
    blocks = conn.execute(
        """
        SELECT block_index, timestamp, previous_hash, current_hash, nonce, block_data_json
        FROM blocks
        ORDER BY block_index ASC
        """
    ).fetchall()

    tampered_blocks: List[Dict[str, Any]] = []
    expected_prev_hash = "0" * 64

    for expected_idx, row in enumerate(blocks):
        idx = int(row["block_index"])
        ts = str(row["timestamp"])
        prev_hash = str(row["previous_hash"])
        stored_hash = str(row["current_hash"])
        nonce = int(row["nonce"])
        data_json = str(row["block_data_json"])

        reasons: List[str] = []
        if idx != expected_idx:
            reasons.append(f"Expected block_index {expected_idx}, found {idx}")

        if prev_hash != expected_prev_hash:
            reasons.append(
                f"Previous hash mismatch: expected {expected_prev_hash[:16]}..., got {prev_hash[:16]}..."
            )

        recomputed_hash = compute_block_hash(idx, ts, prev_hash, nonce, data_json)
        if recomputed_hash != stored_hash:
            reasons.append(
                f"Block hash mismatch: expected {recomputed_hash[:16]}..., stored {stored_hash[:16]}..."
            )

        if idx > 0:
            tx_row = conn.execute(
                """
                SELECT tx_hash, event_type, contract_action, status, application_id, actor_id, payload_json
                FROM transactions
                WHERE block_index = ?
                """,
                (idx,),
            ).fetchone()
            if tx_row is None:
                reasons.append("Missing transaction record for non-genesis block.")
            else:
                try:
                    parsed_block = json.loads(data_json)
                except json.JSONDecodeError:
                    reasons.append("Block data JSON is corrupted.")
                    parsed_block = {}

                if parsed_block.get("tx_hash") != tx_row["tx_hash"]:
                    reasons.append("Transaction hash in transactions table does not match block data.")

        if reasons:
            tampered_blocks.append(
                {
                    "block_index": idx,
                    "stored_hash": stored_hash,
                    "recomputed_hash": recomputed_hash,
                    "reasons": reasons,
                }
            )

        expected_prev_hash = stored_hash

    return {
        "is_valid": len(tampered_blocks) == 0,
        "total_blocks": len(blocks),
        "checked_blocks": len(blocks),
        "tampered_count": len(tampered_blocks),
        "tampered_blocks": tampered_blocks,
        "verified_at": utc_now_iso(),
        "simulation_notice": SIMULATION_NOTICE,
    }


def list_blocks_with_transactions(
    conn: sqlite3.Connection, application_id: Optional[int] = None
) -> List[Dict[str, Any]]:
    ensure_genesis_block(conn)
    if application_id is not None:
        rows = conn.execute(
            """
            SELECT b.block_index, b.timestamp, b.previous_hash, b.current_hash, b.nonce, b.block_data_json,
                   t.tx_hash, t.application_id, t.actor_id, t.event_type, t.contract_action, t.status, t.payload_json
            FROM blocks b
            LEFT JOIN transactions t ON t.block_index = b.block_index
            WHERE t.application_id = ?
            ORDER BY b.block_index DESC
            """,
            (application_id,),
        ).fetchall()
    else:
        rows = conn.execute(
            """
            SELECT b.block_index, b.timestamp, b.previous_hash, b.current_hash, b.nonce, b.block_data_json,
                   t.tx_hash, t.application_id, t.actor_id, t.event_type, t.contract_action, t.status, t.payload_json
            FROM blocks b
            LEFT JOIN transactions t ON t.block_index = b.block_index
            ORDER BY b.block_index DESC
            """
        ).fetchall()

    result: List[Dict[str, Any]] = []
    for r in rows:
        try:
            block_data = json.loads(r["block_data_json"])
        except Exception:
            block_data = {"raw": r["block_data_json"]}
        result.append(
            {
                "block_index": r["block_index"],
                "timestamp": r["timestamp"],
                "previous_hash": r["previous_hash"],
                "current_hash": r["current_hash"],
                "nonce": r["nonce"],
                "tx_hash": r["tx_hash"],
                "application_id": r["application_id"],
                "actor_id": r["actor_id"],
                "event_type": r["event_type"] or block_data.get("event_type"),
                "contract_action": r["contract_action"] or block_data.get("contract_action"),
                "status": r["status"] or block_data.get("status"),
                "block_data": block_data,
            }
        )
    return result
