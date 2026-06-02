"""Агент-Планировщик — создаёт план и подагентов для выполнения миссии."""
from __future__ import annotations

import json
import logging
from typing import Any

from eva.agents.base_agent import BaseAgent
from eva.agents.worker_agent import WorkerAgent

logger = logging.getLogger(__name__)


# Шаблоны планов по типу задачи
TASK_PLAN_TEMPLATES: dict[str, list[dict[str, str]]] = {
    "web_development": [
        {"role": "architect", "description": "Спроектировать структуру проекта и компоненты"},
        {"role": "frontend_dev", "description": "Создать frontend"},
        {"role": "stylist", "description": "Стилизация и CSS"},
        {"role": "qa", "description": "Тестирование результата"},
    ],
    "backend_development": [
        {"role": "architect", "description": "Спроектировать API и модели данных"},
        {"role": "backend_dev", "description": "Реализовать backend логику"},
        {"role": "db_admin", "description": "Настроить базу данных"},
        {"role": "qa", "description": "Тестирование API"},
    ],
    "data_analysis": [
        {"role": "data_collector", "description": "Собрать и подготовить данные"},
        {"role": "analyst", "description": "Провести анализ"},
        {"role": "visualizer", "description": "Создать визуализации"},
    ],
    "bot_development": [
        {"role": "architect", "description": "Спроектировать логику бота"},
        {"role": "bot_dev", "description": "Реализовать бота"},
        {"role": "qa", "description": "Тестирование бота"},
    ],
    "general": [
        {"role": "executor", "description": "Выполнить основную задачу"},
        {"role": "reviewer", "description": "Проверить результат"},
    ],
}


class PlannerAgent(BaseAgent):
    """Создаёт план выполнения и порождает подагентов.

    Логика:
      1. Получает бриф от аналитика
      2. На основе типа задачи выбирает шаблон плана
      3. Создаёт подагентов (WorkerAgent) для каждого шага
      4. Возвращает план и список агентов
    """

    agent_type = "planner"

    def __init__(
        self,
        mission_id: str,
        brief: dict[str, Any],
        **kwargs: Any,
    ) -> None:
        super().__init__(mission_id=mission_id, role="planner", **kwargs)
        self.brief = brief

    def execute(self) -> dict[str, Any]:
        """Создать план и подагентов."""
        task_type = self.brief.get("task_type", "general")
        requirements = self.brief.get("requirements", [])

        logger.info("Planner %s: creating plan for task_type=%s", self.id, task_type)

        # Шаг 1: Выбрать шаблон плана
        plan_steps = self._build_plan(task_type, requirements)

        # Шаг 2: Создать подагентов
        created_agents: list[dict[str, str]] = []
        agent_instances: list[WorkerAgent] = []

        for step in plan_steps:
            agent = WorkerAgent(
                mission_id=self.mission_id,
                role=step["role"],
                task_description=step["description"],
                task_context={
                    "brief": self.brief,
                    "step": step,
                },
            )
            created_agents.append({
                "agent_id": agent.id,
                "role": step["role"],
                "description": step["description"],
            })
            agent_instances.append(agent)
            logger.info("Planner created worker: %s role=%s", agent.id, step["role"])

        # Шаг 3: Сохранить план
        plan = {
            "task_type": task_type,
            "steps": plan_steps,
            "agents": created_agents,
            "requirements": requirements,
        }

        self.write_file("plan.json", json.dumps(plan, indent=2, ensure_ascii=False))

        # Вернуть план + экземпляры агентов для запуска
        plan["_agent_instances"] = agent_instances
        return plan

    def _build_plan(self, task_type: str, requirements: list[str]) -> list[dict[str, str]]:
        """Построить план на основе типа задачи.

        Точка расширения: LLM-генерация плана на основе требований.
        """
        template = TASK_PLAN_TEMPLATES.get(task_type, TASK_PLAN_TEMPLATES["general"])

        # Обогатить описание шагов контекстом из требований
        steps = []
        for step in template:
            enriched = {
                "role": step["role"],
                "description": step["description"],
                "requirements_context": "; ".join(requirements),
            }
            steps.append(enriched)

        return steps
