"""Агент-Исполнитель — динамически создаётся для выполнения конкретного шага миссии.

Каждый worker получает:
  - Собственную рабочую папку
  - Описание задачи и контекст
  - Возможность настроить свою среду под тип задачи
  - Собственный backend (опционально)
"""
from __future__ import annotations

import json
import logging
import subprocess
from typing import Any

from eva.agents.base_agent import BaseAgent

logger = logging.getLogger(__name__)

# Конфигурации среды по роли агента
ENVIRONMENT_TEMPLATES: dict[str, dict[str, Any]] = {
    "frontend_dev": {
        "tools": ["node", "npm"],
        "init_commands": ["npm init -y"],
        "files": {"index.html": "<!DOCTYPE html>\n<html><head><title>Project</title></head><body></body></html>"},
    },
    "backend_dev": {
        "tools": ["python3", "pip"],
        "init_commands": ["python3 -m venv .venv"],
        "files": {"app.py": "# Backend entry point\n"},
    },
    "bot_dev": {
        "tools": ["python3", "pip"],
        "init_commands": ["python3 -m venv .venv"],
        "files": {"bot.py": "# Bot entry point\n"},
    },
    "data_collector": {
        "tools": ["python3"],
        "init_commands": [],
        "files": {"collect.py": "# Data collection script\n"},
    },
    "analyst": {
        "tools": ["python3"],
        "init_commands": [],
        "files": {"analyze.py": "# Analysis script\n"},
    },
    "db_admin": {
        "tools": ["python3", "sqlite3"],
        "init_commands": [],
        "files": {"schema.sql": "-- Database schema\n"},
    },
    "architect": {
        "tools": [],
        "init_commands": [],
        "files": {"architecture.md": "# Architecture\n"},
    },
    "qa": {
        "tools": ["python3"],
        "init_commands": [],
        "files": {"tests.py": "# Test suite\n"},
    },
}


class WorkerAgent(BaseAgent):
    """Рабочий агент — выполняет конкретный шаг плана.

    Сам настраивает свою среду исходя из роли и типа миссии.
    """

    agent_type = "worker"

    def __init__(
        self,
        mission_id: str,
        role: str,
        task_description: str,
        task_context: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(mission_id=mission_id, role=role, **kwargs)
        self.task_description = task_description
        self.task_context = task_context or {}

    def setup_environment(self) -> None:
        """Настроить рабочую среду агента на основе его роли."""
        template = ENVIRONMENT_TEMPLATES.get(self.role, {})

        # Создать начальные файлы
        files = template.get("files", {})
        for filename, content in files.items():
            self.write_file(filename, content)

        # Записать описание задачи
        self.write_file("TASK.md", f"# Задача\n\n{self.task_description}\n")

        # Записать контекст
        if self.task_context:
            self.write_file("context.json", json.dumps(self.task_context, indent=2, ensure_ascii=False))

        # Выполнить команды инициализации
        init_commands = template.get("init_commands", [])
        for cmd in init_commands:
            try:
                subprocess.run(
                    cmd,
                    shell=True,
                    cwd=str(self.workspace),
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
            except (subprocess.TimeoutExpired, OSError) as exc:
                logger.warning("Init command failed in %s: %s — %s", self.id, cmd, exc)

        # Сохранить информацию о среде
        env_info = {
            "role": self.role,
            "tools": template.get("tools", []),
            "files_created": list(files.keys()),
            "init_commands_run": init_commands,
        }
        self.write_file("environment.json", json.dumps(env_info, indent=2, ensure_ascii=False))

        logger.info("Worker %s: environment ready (role=%s)", self.id, self.role)

    def execute(self) -> dict[str, Any]:
        """Выполнить задачу.

        Точка расширения: здесь подключается LLM или внешний backend
        для реального выполнения задачи.

        Сейчас — скелет, который сохраняет результат-заглушку.
        """
        logger.info("Worker %s: executing task (role=%s)", self.id, self.role)

        result = {
            "agent_id": self.id,
            "role": self.role,
            "task": self.task_description,
            "status": "completed",
            "output": f"[PLACEHOLDER] Результат работы агента '{self.role}': {self.task_description}",
            "workspace": str(self.workspace),
            "files": [str(p.relative_to(self.workspace)) for p in self.workspace.rglob("*") if p.is_file()],
        }

        self.write_file("result.json", json.dumps(result, indent=2, ensure_ascii=False))
        return result
