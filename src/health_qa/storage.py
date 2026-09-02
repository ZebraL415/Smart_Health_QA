from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator
from uuid import uuid4


class InteractionStore:
    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path
        database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database_path, timeout=5)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS conversations (
                    conversation_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    archived INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS interactions (
                    request_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    query_text TEXT NOT NULL,
                    status TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    primary_record_id TEXT,
                    confidence_label TEXT,
                    response_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS feedback (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    request_id TEXT NOT NULL,
                    rating TEXT NOT NULL CHECK (rating IN ('helpful', 'unhelpful')),
                    comment TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (request_id) REFERENCES interactions(request_id)
                );
                CREATE TABLE IF NOT EXISTS app_settings (
                    setting_key TEXT PRIMARY KEY,
                    setting_value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )

            columns = {
                row[1]
                for row in connection.execute("PRAGMA table_info(interactions)").fetchall()
            }
            if "conversation_id" not in columns:
                connection.execute("ALTER TABLE interactions ADD COLUMN conversation_id TEXT")

            legacy_rows = connection.execute(
                """
                SELECT request_id, created_at, query_text
                FROM interactions
                WHERE conversation_id IS NULL OR conversation_id = ''
                """
            ).fetchall()
            for row in legacy_rows:
                conversation_id = f"legacy_{row['request_id']}"
                title = self._title_from_query(row["query_text"])
                connection.execute(
                    """
                    INSERT OR IGNORE INTO conversations (
                        conversation_id, title, created_at, updated_at, archived
                    ) VALUES (?, ?, ?, ?, 0)
                    """,
                    (conversation_id, title, row["created_at"], row["created_at"]),
                )
                connection.execute(
                    "UPDATE interactions SET conversation_id = ? WHERE request_id = ?",
                    (conversation_id, row["request_id"]),
                )

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _title_from_query(query: str) -> str:
        compact = " ".join(query.strip().split())
        if not compact:
            return "新对话"
        return compact[:24] + ("…" if len(compact) > 24 else "")

    def create_conversation(self, title: str = "新对话") -> dict[str, Any]:
        conversation_id = f"c_{uuid4().hex[:16]}"
        now = self._now()
        clean_title = self._title_from_query(title) if title.strip() else "新对话"
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO conversations (
                    conversation_id, title, created_at, updated_at, archived
                ) VALUES (?, ?, ?, ?, 0)
                """,
                (conversation_id, clean_title, now, now),
            )
        return {
            "conversation_id": conversation_id,
            "title": clean_title,
            "created_at": now,
            "updated_at": now,
            "turn_count": 0,
            "last_query": "",
        }

    def conversation_exists(self, conversation_id: str) -> bool:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT 1 FROM conversations WHERE conversation_id = ? AND archived = 0",
                (conversation_id,),
            ).fetchone()
        return row is not None

    def save_interaction(self, payload: dict[str, Any], conversation_id: str) -> None:
        primary = payload.get("primary") or {}
        confidence = payload.get("confidence") or {}
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO interactions (
                    request_id, created_at, query_text, status, mode,
                    primary_record_id, confidence_label, response_json, conversation_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(request_id) DO UPDATE SET
                    created_at = excluded.created_at,
                    query_text = excluded.query_text,
                    status = excluded.status,
                    mode = excluded.mode,
                    primary_record_id = excluded.primary_record_id,
                    confidence_label = excluded.confidence_label,
                    response_json = excluded.response_json,
                    conversation_id = excluded.conversation_id
                """,
                (
                    payload["request_id"],
                    payload["created_at"],
                    payload.get("query", ""),
                    payload.get("status", "unknown"),
                    payload.get("mode", "unknown"),
                    primary.get("record_id"),
                    confidence.get("label"),
                    json.dumps(payload, ensure_ascii=False),
                    conversation_id,
                ),
            )
            conversation = connection.execute(
                "SELECT title FROM conversations WHERE conversation_id = ?",
                (conversation_id,),
            ).fetchone()
            if conversation is None:
                raise ValueError("conversation_id 不存在")
            title = conversation["title"]
            if title == "新对话":
                title = self._title_from_query(payload.get("query", ""))
            connection.execute(
                """
                UPDATE conversations
                SET title = ?,
                    updated_at = CASE
                        WHEN updated_at < ? THEN ?
                        ELSE updated_at
                    END
                WHERE conversation_id = ?
                """,
                (
                    title,
                    payload["created_at"],
                    payload["created_at"],
                    conversation_id,
                ),
            )

    def conversation_context(self, conversation_id: str, limit: int = 3) -> tuple[str, ...]:
        safe_limit = min(max(limit, 1), 8)
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT query_text
                FROM interactions
                WHERE conversation_id = ?
                ORDER BY rowid DESC
                LIMIT ?
                """,
                (conversation_id, safe_limit),
            ).fetchall()
        return tuple(row["query_text"] for row in reversed(rows))

    def conversation_turn_context(
        self, conversation_id: str, limit: int = 3
    ) -> tuple[dict[str, Any], ...]:
        """返回最近轮次的脱敏结构状态，用于识别上轮主题与已展示方案。"""
        safe_limit = min(max(limit, 1), 8)
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT query_text, response_json
                FROM interactions
                WHERE conversation_id = ?
                ORDER BY rowid DESC
                LIMIT ?
                """,
                (conversation_id, safe_limit),
            ).fetchall()
        turns: list[dict[str, Any]] = []
        for row in reversed(rows):
            try:
                response = json.loads(row["response_json"])
            except (TypeError, json.JSONDecodeError):
                response = {}
            primary = response.get("primary") if isinstance(response, dict) else None
            related = response.get("related", []) if isinstance(response, dict) else []
            turns.append(
                {
                    "query": row["query_text"],
                    "status": str(response.get("status", "")) if isinstance(response, dict) else "",
                    "primary": primary if isinstance(primary, dict) else None,
                    "related": [item for item in related if isinstance(item, dict)],
                }
            )
        return tuple(turns)

    def conversations(self, limit: int = 50) -> list[dict[str, Any]]:
        safe_limit = min(max(limit, 1), 100)
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT
                    c.conversation_id,
                    c.title,
                    c.created_at,
                    c.updated_at,
                    COUNT(i.request_id) AS turn_count,
                    COALESCE((
                        SELECT latest.query_text
                        FROM interactions AS latest
                        WHERE latest.conversation_id = c.conversation_id
                        ORDER BY latest.rowid DESC
                        LIMIT 1
                    ), '') AS last_query
                FROM conversations AS c
                LEFT JOIN interactions AS i ON i.conversation_id = c.conversation_id
                WHERE c.archived = 0
                GROUP BY c.conversation_id
                ORDER BY c.updated_at DESC
                LIMIT ?
                """,
                (safe_limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def conversation(self, conversation_id: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT conversation_id, title, created_at, updated_at
                FROM conversations
                WHERE conversation_id = ? AND archived = 0
                """,
                (conversation_id,),
            ).fetchone()
            if row is None:
                return None
            messages = connection.execute(
                """
                SELECT response_json
                FROM interactions
                WHERE conversation_id = ?
                ORDER BY rowid ASC
                """,
                (conversation_id,),
            ).fetchall()
        payload = dict(row)
        payload["turns"] = [json.loads(item["response_json"]) for item in messages]
        return payload

    def delete_conversation(self, conversation_id: str) -> dict[str, Any]:
        """从正常界面隐藏对话；交互正文保留，避免误操作造成不可恢复丢失。"""
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT title
                FROM conversations
                WHERE conversation_id = ? AND archived = 0
                """,
                (conversation_id,),
            ).fetchone()
            if row is None:
                raise ValueError("conversation_id 不存在")
            connection.execute(
                """
                UPDATE conversations
                SET archived = 1, updated_at = ?
                WHERE conversation_id = ?
                """,
                (self._now(), conversation_id),
            )
        return {
            "ok": True,
            "conversation_id": conversation_id,
            "title": row["title"],
            "deleted": True,
            "recoverable": True,
        }

    def get_setting(self, key: str) -> Any | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT setting_value FROM app_settings WHERE setting_key = ?",
                (key,),
            ).fetchone()
        return json.loads(row["setting_value"]) if row else None

    def set_setting(self, key: str, value: Any) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO app_settings (setting_key, setting_value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(setting_key) DO UPDATE SET
                    setting_value = excluded.setting_value,
                    updated_at = excluded.updated_at
                """,
                (key, json.dumps(value, ensure_ascii=False), self._now()),
            )

    def save_feedback(self, request_id: str, rating: str, comment: str = "") -> int:
        if rating not in {"helpful", "unhelpful"}:
            raise ValueError("rating 仅支持 helpful 或 unhelpful")
        with self._connect() as connection:
            interaction = connection.execute(
                "SELECT 1 FROM interactions WHERE request_id = ?", (request_id,)
            ).fetchone()
            if interaction is None:
                raise ValueError("request_id 不存在")
            cursor = connection.execute(
                "INSERT INTO feedback (request_id, rating, comment, created_at) VALUES (?, ?, ?, ?)",
                (
                    request_id,
                    rating,
                    comment[:500],
                    datetime.now(timezone.utc).isoformat(),
                ),
            )
            return int(cursor.lastrowid)

    def history(self, limit: int = 20) -> list[dict[str, Any]]:
        safe_limit = min(max(limit, 1), 100)
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT request_id, created_at, query_text, status, mode,
                       primary_record_id, confidence_label
                FROM interactions
                ORDER BY rowid DESC
                LIMIT ?
                """,
                (safe_limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def counts(self) -> dict[str, int]:
        with self._connect() as connection:
            interactions = connection.execute("SELECT COUNT(*) FROM interactions").fetchone()[0]
            feedback = connection.execute("SELECT COUNT(*) FROM feedback").fetchone()[0]
            conversations = connection.execute(
                "SELECT COUNT(*) FROM conversations WHERE archived = 0"
            ).fetchone()[0]
        return {
            "interactions": int(interactions),
            "feedback": int(feedback),
            "conversations": int(conversations),
        }
