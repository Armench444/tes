"""Оркестратор — центральный координатор мульти-агентной системы.

Поток:
  Задача → Оркестратор
    → Агент-Аналитик (уточняет требования)
    → Агент-Планировщик (создаёт подагентов)
    → Подагенты (работают параллельно)
    → Результат собирается
"""
from __future__ import annotations

import json
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Callable

from eva import db
from eva.agents.analyst_agent import AnalystAgent
from eva.agents.planner_agent import PlannerAgent
from eva.agents.worker_agent import WorkerAgent
from eva.config import MAX_PARALLEL_AGENTS
from eva.missions.mission import Mission

logger = logging.getLogger(__name__)


class Orchestrator:
    """Главный оркестратор мульти-агентной системы.

    Использование:
        orch = Orchestrator()
        result = orch.run("Создать REST API для управления задачами")
    """

    def __init__(
        self,
        question_callback: Callable[[str, list[str]], list[str]] | None = None,
        max_parallel: int = MAX_PARALLEL_AGENTS,
    ) -> None:
        """
        Args:
            question_callback: функция для получения ответов на уточняющие вопросы.
                Сигнатура: (task_text, questions) -> answers
                Если None — аналитик пропустит этап вопросов.
            max_parallel: максимальное число параллельно работающих агентов.
        """
        db.init_db()
        self.question_callback = question_callback
        self.max_parallel = max_parallel

    def run(self, task: str) -> dict[str, Any]:
        """Выполнить полный цикл миссии.

        Returns:
            dict с результатами миссии, планом и результатами каждого агента.
        """
        # ── 1. Создать миссию ────────────────────────────────
        mission = Mission.create(task)
        logger.info("Mission created: %s", mission.id)

        try:
            # ── 2. Анализ задачи ─────────────────────────────
            mission.set_state("analyzing")
            brief = self._run_analysis(mission)
            mission.update_context({"brief": brief})

            # ── 3. Планирование ──────────────────────────────
            mission.set_state("planning")
            plan = self._run_planning(mission, brief)
            mission.update_context({"plan": {k: v for k, v in plan.items() if k != "_agent_instances"}})

            # ── 4. Параллельное выполнение ────────────────────
            mission.set_state("executing")
            worker_instances = plan.get("_agent_instances", [])
            results = self._run_workers(mission, worker_instances)

            # ── 5. Собрать результат ─────────────────────────
            final_result = self._collect_results(mission, brief, plan, results)
            mission.set_result(json.dumps(final_result, ensure_ascii=False))

            logger.info("Mission %s completed successfully", mission.id)
            return final_result

        except Exception as exc:
            logger.exception("Mission %s failed: %s", mission.id, exc)
            mission.fail(str(exc))
            raise

    def run_async(self, task: str) -> Mission:
        """Создать миссию и вернуть объект для отслеживания (без блокировки).

        Для будущего расширения: запуск в фоне.
        """
        mission = Mission.create(task)
        return mission

    # ── Внутренние этапы ─────────────────────────────────────

    def _run_analysis(self, mission: Mission) -> dict[str, Any]:
        """Запустить агента-аналитика."""
        analyst = AnalystAgent(
            mission_id=mission.id,
            task_text=mission.task,
            question_callback=self.question_callback,
        )
        brief = analyst.run()
        logger.info("Analysis complete for mission %s: type=%s", mission.id, brief.get("task_type"))
        return brief

    def _run_planning(self, mission: Mission, brief: dict[str, Any]) -> dict[str, Any]:
        """Запустить агента-планировщика."""
        planner = PlannerAgent(mission_id=mission.id, brief=brief)
        plan = planner.run()
        agent_count = len(plan.get("agents", []))
        logger.info("Planning complete for mission %s: %d agents created", mission.id, agent_count)
        return plan

    def _run_workers(self, mission: Mission, workers: list[WorkerAgent]) -> list[dict[str, Any]]:
        """Запустить подагентов параллельно."""
        if not workers:
            return []

        results: list[dict[str, Any]] = []
        errors: list[dict[str, Any]] = []

        with ThreadPoolExecutor(max_workers=min(len(workers), self.max_parallel)) as pool:
            future_to_agent = {pool.submit(w.run): w for w in workers}

            for future in as_completed(future_to_agent):
                agent = future_to_agent[future]
                try:
                    result = future.result()
                    results.append(result)
                    logger.info("Worker %s completed (role=%s)", agent.id, agent.role)
                except Exception as exc:
                    error_info = {
                        "agent_id": agent.id,
                        "role": agent.role,
                        "error": str(exc),
                    }
                    errors.append(error_info)
                    logger.error("Worker %s failed (role=%s): %s", agent.id, agent.role, exc)

        if errors:
            mission.update_context({"worker_errors": errors})

        return results

    def _collect_results(
        self,
        mission: Mission,
        brief: dict[str, Any],
        plan: dict[str, Any],
        worker_results: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Собрать финальный результат миссии."""
        return {
            "mission_id": mission.id,
            "task": mission.task,
            "task_type": brief.get("task_type", "unknown"),
            "status": "completed",
            "brief": brief,
            "plan": {
                "task_type": plan.get("task_type"),
                "steps": plan.get("steps", []),
                "agents": plan.get("agents", []),
            },
            "results": worker_results,
            "summary": self._build_summary(worker_results),
        }

    def _build_summary(self, results: list[dict[str, Any]]) -> str:
        """Построить текстовое резюме результатов.

        Точка расширения: LLM-суммаризация.
        """
        if not results:
            return "Нет результатов."
        lines = [f"Выполнено {len(results)} шагов:"]
        for r in results:
            lines.append(f"  - [{r.get('role', '?')}] {r.get('status', '?')}: {r.get('output', '')[:100]}")
        return "\n".join(lines)

    # ── Утилиты ──────────────────────────────────────────────

    def get_mission(self, mission_id: str) -> Mission | None:
        """Получить миссию по ID."""
        return Mission.get(mission_id)

    def list_missions(self) -> list[dict[str, Any]]:
        """Список всех миссий."""
        rows = db.execute("SELECT id, task, state, created_at FROM missions ORDER BY created_at DESC")
        return [dict(r) for r in rows]

    def list_agents(self, mission_id: str) -> list[dict[str, Any]]:
        """Список агентов миссии."""
        rows = db.execute(
            "SELECT id, role, agent_type, state, workspace_path, created_at "
            "FROM agents WHERE mission_id = ? ORDER BY created_at",
            (mission_id,),
        )
        return [dict(r) for r in rows]
