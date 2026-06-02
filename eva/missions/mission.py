"""Модель миссии и менеджер жизненного цикла."""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from typing import Any

from eva import db


@dataclass
class Mission:
    id: str
    task: str
    state: str = "pending"
    context: dict[str, Any] = field(default_factory=dict)
    result: str | None = None

    @staticmethod
    def create(task: str) -> Mission:
        """Создать новую миссию."""
        mission_id = f"mission-{uuid.uuid4().hex[:12]}"
        db.insert(
            "INSERT INTO missions (id, task, state, context) VALUES (?, ?, 'pending', '{}')",
            (mission_id, task),
        )
        return Mission(id=mission_id, task=task)

    @staticmethod
    def get(mission_id: str) -> Mission | None:
        """Получить миссию по ID."""
        row = db.one("SELECT * FROM missions WHERE id = ?", (mission_id,))
        if not row:
            return None
        return Mission(
            id=row["id"],
            task=row["task"],
            state=row["state"],
            context=json.loads(row["context"] or "{}"),
            result=row["result"],
        )

    def set_state(self, state: str) -> None:
        """Обновить состояние миссии."""
        self.state = state
        db.execute(
            "UPDATE missions SET state = ?, updated_at = datetime('now') WHERE id = ?",
            (state, self.id),
        )

    def set_result(self, result: str) -> None:
        """Записать результат миссии."""
        self.result = result
        db.execute(
            "UPDATE missions SET result = ?, state = 'completed', updated_at = datetime('now') WHERE id = ?",
            (result, self.id),
        )

    def update_context(self, data: dict[str, Any]) -> None:
        """Обновить контекст миссии (merge)."""
        self.context.update(data)
        db.save_json("missions", self.id, "context", self.context)

    def fail(self, reason: str) -> None:
        """Пометить миссию как провалившуюся."""
        self.state = "failed"
        self.result = reason
        db.execute(
            "UPDATE missions SET state = 'failed', result = ?, updated_at = datetime('now') WHERE id = ?",
            (reason, self.id),
        )
