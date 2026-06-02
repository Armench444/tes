"""Агент-Аналитик — уточняет требования задачи через вопросы."""
from __future__ import annotations

import json
import logging
from typing import Any, Callable

from eva.agents.base_agent import BaseAgent

logger = logging.getLogger(__name__)


class AnalystAgent(BaseAgent):
    """Анализирует задачу и уточняет требования.

    Логика:
      1. Получает текст задачи
      2. Генерирует уточняющие вопросы (через callback или встроенную логику)
      3. Собирает ответы
      4. Формирует структурированный бриф для планировщика
    """

    agent_type = "analyst"

    def __init__(
        self,
        mission_id: str,
        task_text: str,
        question_callback: Callable[[str, list[str]], list[str]] | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(mission_id=mission_id, role="analyst", **kwargs)
        self.task_text = task_text
        self.question_callback = question_callback

    def execute(self) -> dict[str, Any]:
        """Проанализировать задачу и вернуть бриф."""
        logger.info("Analyst %s: analyzing task", self.id)

        # Шаг 1: Классифицировать тип задачи
        task_type = self._classify_task(self.task_text)

        # Шаг 2: Сгенерировать вопросы
        questions = self._generate_questions(self.task_text, task_type)

        # Шаг 3: Получить ответы (через callback или пропустить)
        answers = {}
        if questions and self.question_callback:
            self.send_message(json.dumps({"questions": questions}, ensure_ascii=False))
            raw_answers = self.question_callback(self.task_text, questions)
            answers = dict(zip(questions, raw_answers))
            for q, a in answers.items():
                self.receive_message(json.dumps({"question": q, "answer": a}, ensure_ascii=False))

        # Шаг 4: Сформировать бриф
        brief = {
            "original_task": self.task_text,
            "task_type": task_type,
            "questions_asked": questions,
            "answers": answers,
            "requirements": self._extract_requirements(self.task_text, answers),
        }

        self.write_file("brief.json", json.dumps(brief, indent=2, ensure_ascii=False))
        return brief

    def _classify_task(self, text: str) -> str:
        """Определить тип задачи по тексту.

        Точка расширения: здесь можно подключить LLM или правила.
        """
        text_lower = text.lower()
        if any(w in text_lower for w in ("сайт", "web", "frontend", "html", "react")):
            return "web_development"
        if any(w in text_lower for w in ("api", "backend", "сервер", "server", "endpoint")):
            return "backend_development"
        if any(w in text_lower for w in ("данные", "data", "анализ", "analysis", "csv")):
            return "data_analysis"
        if any(w in text_lower for w in ("бот", "bot", "telegram", "discord")):
            return "bot_development"
        if any(w in text_lower for w in ("тест", "test", "qa", "проверка")):
            return "testing"
        if any(w in text_lower for w in ("дизайн", "design", "ui", "ux", "макет")):
            return "design"
        if any(w in text_lower for w in ("devops", "deploy", "docker", "ci/cd")):
            return "devops"
        return "general"

    def _generate_questions(self, text: str, task_type: str) -> list[str]:
        """Сгенерировать уточняющие вопросы.

        Точка расширения: подключить LLM для умных вопросов.
        """
        questions = []

        # Общие вопросы
        if len(text.split()) < 10:
            questions.append("Можете подробнее описать задачу?")

        # Вопросы по типу задачи
        type_questions = {
            "web_development": [
                "Какой стек технологий предпочитаете?",
                "Есть ли макеты или референсы дизайна?",
            ],
            "backend_development": [
                "Какой язык/фреймворк для backend?",
                "Какая база данных нужна?",
            ],
            "data_analysis": [
                "В каком формате исходные данные?",
                "Какие метрики или выводы нужны?",
            ],
            "bot_development": [
                "Для какой платформы бот?",
                "Какие команды должен поддерживать?",
            ],
            "testing": [
                "Что именно нужно протестировать?",
                "Есть ли существующие тесты?",
            ],
            "design": [
                "Для какой платформы дизайн (web/mobile)?",
                "Есть ли брендбук или стилевые гайды?",
            ],
            "devops": [
                "Какой облачный провайдер?",
                "Есть ли существующая инфраструктура?",
            ],
        }
        questions.extend(type_questions.get(task_type, ["Какой результат вы ожидаете?"]))
        return questions

    def _extract_requirements(self, text: str, answers: dict[str, str]) -> list[str]:
        """Извлечь требования из текста задачи и ответов.

        Точка расширения: NLP/LLM extraction.
        """
        requirements = [f"Задача: {text}"]
        for question, answer in answers.items():
            requirements.append(f"{question} → {answer}")
        return requirements
