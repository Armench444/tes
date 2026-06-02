#!/usr/bin/env python3
"""Точка входа мульти-агентной системы EVA.

Примеры запуска:
    # Интерактивный режим (с вопросами в консоли)
    python -m eva.main --interactive "Создать REST API для управления задачами"

    # Автоматический режим (без вопросов)
    python -m eva.main "Создать REST API для управления задачами"

    # Список миссий
    python -m eva.main --list
"""
from __future__ import annotations

import argparse
import json
import logging
import sys

from eva.orchestrator import Orchestrator

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("eva")


def interactive_callback(task_text: str, questions: list[str]) -> list[str]:
    """Спросить пользователя в консоли."""
    print(f"\n{'='*60}")
    print(f"Задача: {task_text}")
    print(f"{'='*60}")
    print("Уточняющие вопросы:\n")
    answers = []
    for i, q in enumerate(questions, 1):
        answer = input(f"  {i}. {q}\n     → ")
        answers.append(answer)
    print()
    return answers


def main() -> None:
    parser = argparse.ArgumentParser(description="EVA — мульти-агентная система")
    parser.add_argument("task", nargs="?", help="Текст задачи")
    parser.add_argument("--interactive", "-i", action="store_true", help="Интерактивный режим с вопросами")
    parser.add_argument("--list", "-l", action="store_true", help="Показать список миссий")
    parser.add_argument("--mission", "-m", help="Показать детали миссии по ID")
    parser.add_argument("--agents", "-a", help="Показать агентов миссии по ID")
    parser.add_argument("--parallel", "-p", type=int, default=10, help="Макс. параллельных агентов")

    args = parser.parse_args()

    callback = interactive_callback if args.interactive else None
    orch = Orchestrator(question_callback=callback, max_parallel=args.parallel)

    if args.list:
        missions = orch.list_missions()
        if not missions:
            print("Нет миссий.")
        else:
            for m in missions:
                print(f"  [{m['state']:>10}] {m['id']}  {m['task'][:60]}  ({m['created_at']})")
        return

    if args.mission:
        mission = orch.get_mission(args.mission)
        if not mission:
            print(f"Миссия не найдена: {args.mission}")
            sys.exit(1)
        print(json.dumps({
            "id": mission.id,
            "task": mission.task,
            "state": mission.state,
            "context": mission.context,
            "result": mission.result,
        }, indent=2, ensure_ascii=False))
        return

    if args.agents:
        agents = orch.list_agents(args.agents)
        if not agents:
            print(f"Агенты не найдены для миссии: {args.agents}")
        else:
            for a in agents:
                print(f"  [{a['state']:>12}] {a['id']}  role={a['role']}  type={a['agent_type']}  ws={a['workspace_path']}")
        return

    if not args.task:
        parser.print_help()
        sys.exit(1)

    # ── Запуск миссии ────────────────────────────────────────
    print(f"\n🚀 Запуск миссии: {args.task}\n")

    result = orch.run(args.task)

    print(f"\n{'='*60}")
    print(f"МИССИЯ ЗАВЕРШЕНА: {result['mission_id']}")
    print(f"{'='*60}")
    print(f"Тип задачи: {result['task_type']}")
    print(f"Агентов создано: {len(result['plan']['agents'])}")
    print(f"\nРезультаты:")
    for r in result["results"]:
        print(f"  [{r['role']}] {r['status']}: {r.get('output', '')[:80]}")
    print(f"\nРезюме:\n{result['summary']}")
    print()


if __name__ == "__main__":
    main()
