"""Базовый агент — фундамент для всех типов агентов.

Каждый агент получает:
  - Уникальный ID
  - Собственную рабочую папку (workspace)
  - Собственный файл настроек (config.json)
  - Привязку к миссии
  - Возможность интеграции своего backend
"""
from __future__ import annotations

import json
import logging
import shutil
import uuid
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from eva import db
from eva.config import WORKSPACES_DIR

logger = logging.getLogger(__name__)


class BaseAgent(ABC):
    """Базовый класс агента."""

    agent_type: str = "base"

    def __init__(
        self,
        mission_id: str,
        role: str,
        agent_id: str | None = None,
        config: dict[str, Any] | None = None,
    ) -> None:
        self.id = agent_id or f"agent-{uuid.uuid4().hex[:12]}"
        self.mission_id = mission_id
        self.role = role
        self.state = "created"
        self.config = config or {}
        self.result: Any = None

        # Рабочая папка агента
        self.workspace = WORKSPACES_DIR / self.id
        self.workspace.mkdir(parents=True, exist_ok=True)

        # Сохранить конфиг в файл
        self._write_config()

        # Записать в БД
        db.insert(
            "INSERT INTO agents (id, mission_id, role, agent_type, state, config, workspace_path) "
            "VALUES (?, ?, ?, ?, 'created', ?, ?)",
            (
                self.id,
                self.mission_id,
                self.role,
                self.agent_type,
                json.dumps(self.config, ensure_ascii=False),
                str(self.workspace),
            ),
        )
        logger.info("Agent created: %s [%s] role=%s", self.id, self.agent_type, self.role)

    # ── Жизненный цикл ──────────────────────────────────────

    def run(self) -> Any:
        """Запустить агента: init → execute → finalize."""
        try:
            self._set_state("initializing")
            self.setup_environment()

            self._set_state("running")
            self.result = self.execute()

            self._set_state("completed")
            self._save_result(self.result)
            return self.result
        except Exception as exc:
            logger.exception("Agent %s failed: %s", self.id, exc)
            self._set_state("failed")
            self._save_result(str(exc))
            raise

    @abstractmethod
    def execute(self) -> Any:
        """Основная логика агента. Реализуется в подклассах."""

    def setup_environment(self) -> None:
        """Подготовить рабочую среду. Переопределяется по необходимости."""

    def teardown(self) -> None:
        """Очистить ресурсы агента."""
        logger.info("Agent teardown: %s", self.id)

    # ── Workspace ────────────────────────────────────────────

    def workspace_path(self, *parts: str) -> Path:
        """Получить путь внутри рабочей папки агента."""
        return self.workspace.joinpath(*parts)

    def write_file(self, name: str, content: str) -> Path:
        """Записать файл в рабочую папку."""
        path = self.workspace_path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def read_file(self, name: str) -> str | None:
        """Прочитать файл из рабочей папки."""
        path = self.workspace_path(name)
        if path.exists():
            return path.read_text(encoding="utf-8")
        return None

    def cleanup_workspace(self) -> None:
        """Удалить рабочую папку агента."""
        if self.workspace.exists():
            shutil.rmtree(self.workspace)

    # ── Сообщения (лог общения агента) ───────────────────────

    def send_message(self, content: str) -> None:
        """Агент отправляет сообщение (наружу)."""
        db.insert(
            "INSERT INTO agent_messages (agent_id, direction, content) VALUES (?, 'out', ?)",
            (self.id, content),
        )

    def receive_message(self, content: str) -> None:
        """Агент получает сообщение (входящее)."""
        db.insert(
            "INSERT INTO agent_messages (agent_id, direction, content) VALUES (?, 'in', ?)",
            (self.id, content),
        )

    def get_messages(self) -> list[dict[str, str]]:
        """Получить историю сообщений агента."""
        rows = db.execute(
            "SELECT direction, content, created_at FROM agent_messages WHERE agent_id = ? ORDER BY id",
            (self.id,),
        )
        return [{"direction": r["direction"], "content": r["content"], "time": r["created_at"]} for r in rows]

    # ── Backend интеграция ───────────────────────────────────

    def register_backend(self, backend_config: dict[str, Any]) -> None:
        """Зарегистрировать собственный backend для агента."""
        self.config["backend"] = backend_config
        self._write_config()
        db.save_json("agents", self.id, "config", self.config)

    def get_backend_config(self) -> dict[str, Any] | None:
        """Получить конфигурацию backend агента."""
        return self.config.get("backend")

    # ── Внутренние методы ────────────────────────────────────

    def _set_state(self, state: str) -> None:
        self.state = state
        db.execute(
            "UPDATE agents SET state = ?, updated_at = datetime('now') WHERE id = ?",
            (state, self.id),
        )

    def _save_result(self, result: Any) -> None:
        if isinstance(result, str):
            text = result
        elif isinstance(result, dict):
            serializable = {k: v for k, v in result.items() if not k.startswith("_")}
            text = json.dumps(serializable, ensure_ascii=False, default=str)
        else:
            text = json.dumps(result, ensure_ascii=False, default=str)
        db.execute(
            "UPDATE agents SET result = ?, updated_at = datetime('now') WHERE id = ?",
            (text, self.id),
        )

    def _write_config(self) -> None:
        config_path = self.workspace_path("config.json")
        config_path.write_text(json.dumps(self.config, indent=2, ensure_ascii=False), encoding="utf-8")

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} id={self.id} role={self.role} state={self.state}>"
