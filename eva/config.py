"""Глобальные настройки системы."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
WORKSPACES_DIR = ROOT / "eva" / "workspaces"
DB_PATH = DATA_DIR / "eva.sqlite"
LOG_DIR = ROOT / "logs"

# Лимиты параллелизма
MAX_PARALLEL_AGENTS = int(os.environ.get("EVA_MAX_PARALLEL", "10"))

# Таймауты (секунды)
AGENT_TIMEOUT = int(os.environ.get("EVA_AGENT_TIMEOUT", "300"))
ANALYST_TIMEOUT = int(os.environ.get("EVA_ANALYST_TIMEOUT", "60"))

# Состояния миссии
MISSION_STATES = ("pending", "analyzing", "planning", "executing", "completed", "failed")

# Состояния агента
AGENT_STATES = ("created", "initializing", "running", "completed", "failed", "stopped")
