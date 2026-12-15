"""Approval queue for external actions (v0.2 phase B, issue #9).

Write tools never run directly. Calling one creates a pending approval
with the exact tool and arguments; the owner approves or rejects it
(CLI, dashboard, or a channel later), and only then does it execute.
Approvals are single-use and record their outcome.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from aboard.connectors.google.store import aboard_home


class ApprovalError(Exception):
    pass


def describe(tool_name: str, arguments: dict) -> str:
    """Human-readable summary shown to the owner before they decide."""
    if tool_name == "calendar.create_event":
        return (f"Create calendar event '{arguments.get('summary')}' "
                f"at {arguments.get('start')} → {arguments.get('end')}")
    if tool_name == "gmail.create_draft":
        return (f"Create Gmail draft to {arguments.get('to')}: "
                f"'{arguments.get('subject')}'")
    if tool_name == "gmail.send":
        return (f"Send email to {arguments.get('to')}: "
                f"'{arguments.get('subject')}'")
    return f"{tool_name} {json.dumps(arguments, ensure_ascii=False)}"


class ApprovalStore:
    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or (aboard_home() / "aboard.db")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS approvals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tool_name TEXT NOT NULL,
                arguments TEXT NOT NULL,
                description TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                created_utc TEXT NOT NULL,
                decided_utc TEXT,
                result TEXT
            )
            """
        )
        self.conn.commit()

    def create(self, tool_name: str, arguments: dict) -> dict:
        cursor = self.conn.execute(
            "INSERT INTO approvals (tool_name, arguments, description, "
            "created_utc) VALUES (?, ?, ?, ?)",
            (tool_name, json.dumps(arguments),
             describe(tool_name, arguments),
             datetime.now(timezone.utc).isoformat()),
        )
        self.conn.commit()
        return self.get(cursor.lastrowid)

    def get(self, approval_id: int) -> dict:
        row = self.conn.execute(
            "SELECT * FROM approvals WHERE id = ?", (approval_id,)).fetchone()
        if row is None:
            raise ApprovalError(f"No approval #{approval_id}")
        return self._row(row)

    def list(self, status: str | None = "pending") -> list[dict]:
        if status:
            rows = self.conn.execute(
                "SELECT * FROM approvals WHERE status = ? ORDER BY id",
                (status,)).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM approvals ORDER BY id DESC LIMIT 50").fetchall()
        return [self._row(row) for row in rows]

    def decide(self, approval_id: int, status: str,
               result: str | None = None) -> dict:
        self.conn.execute(
            "UPDATE approvals SET status = ?, decided_utc = ?, result = ? "
            "WHERE id = ?",
            (status, datetime.now(timezone.utc).isoformat(), result,
             approval_id),
        )
        self.conn.commit()
        return self.get(approval_id)

    @staticmethod
    def _row(row: sqlite3.Row) -> dict:
        item = dict(row)
        item["arguments"] = json.loads(item["arguments"])
        return item


def approve(approval_id: int, store: ApprovalStore | None = None) -> dict:
    """Execute a pending approval exactly once, recording the outcome."""
    from aboard.core.tools import call_tool

    store = store or ApprovalStore()
    item = store.get(approval_id)
    if item["status"] != "pending":
        raise ApprovalError(
            f"Approval #{approval_id} is already {item['status']}")
    try:
        result = call_tool(item["tool_name"], item["arguments"],
                           pre_approved=True)
    except Exception as exc:
        store.decide(approval_id, "failed", str(exc)[:500])
        raise
    return store.decide(
        approval_id, "approved",
        json.dumps(result, ensure_ascii=False, default=str)[:2000])


def reject(approval_id: int, store: ApprovalStore | None = None) -> dict:
    store = store or ApprovalStore()
    item = store.get(approval_id)
    if item["status"] != "pending":
        raise ApprovalError(
            f"Approval #{approval_id} is already {item['status']}")
    return store.decide(approval_id, "rejected")
