"""Юнит-тесты не требуют запущенного стенда: проверяют чистую логику сервисов."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load_module(name: str, relative_path: str):
    """Модуль сервиса по пути к файлу: пакеты всех сервисов называются одинаково («app»), обычный импорт их спутает."""
    spec = importlib.util.spec_from_file_location(name, ROOT / relative_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
