"""Построение промпта из рубрики. Тексты критериев берутся только из JSON."""
from __future__ import annotations

from .code_checks import CodeCheck
from .rubrics import Rubric

import ast
import json
from pathlib import Path

SYSTEM = Path(__file__).with_name("instructions.txt").read_text(encoding="utf-8")


def build_user_prompt(rubric: Rubric, code: str, check: CodeCheck, facts=None, context=None) -> str:
    if (check.method == "ast" and check.ok and len(rubric.criteria) == 1
            and rubric.criteria[0].text.casefold().rstrip(".") in {
                "названия переменных понятны и отражают их назначение", "названия переменных понятные"}):
        # Для оценки имён изолируем объявления от ошибок арифметики и чужих имён из эталона.
        tree = ast.parse(code)
        identifiers = list(dict.fromkeys(n.id for n in ast.walk(tree)
                                         if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)))
        roles = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
                key = node.targets[0].id
                if isinstance(node.value, ast.List):
                    roles[key] = "список"
                elif isinstance(node.value, ast.Subscript):
                    roles[key] = "кандидат на экстремум"
                elif isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name):
                    roles[key] = node.value.func.id
            if isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name) and isinstance(node.op, ast.Add):
                roles[node.target.id] = "накопление суммы"
            if isinstance(node, ast.For) and isinstance(node.target, ast.Name):
                roles[node.target.id] = "элемент при обходе"
        return json.dumps({
            "Режим": "Повторная проверка имён" if context else "Проверка имён",
            "Задача": rubric.task,
            "Имена переменных из работы": identifiers,
            "Роли в алгоритме": roles,
            "Инструкция": "Оцени только смысл названий. Достаточно общепринятых слов по теме задания. "
                          "Не требуй пояснений или замены синонимами. В evidence скопируй одно имя.",
            "Критерии": [{"id": rubric.criteria[0].id, "требование": rubric.criteria[0].text}]
        }, ensure_ascii=False)
    return json.dumps({
        "Режим": "Повторная проверка. Верни только id из поля Критерии." if context else "Первичная проверка",
        "Предмет": rubric.subject,
        "Лабораторная": rubric.title,
        "Задание": rubric.task,
        "Эталон": rubric.reference,
        "Первый разбор (может содержать ошибки)": context,
        "Работа студента": code,
        "Факты анализа по id (уже проверены, не добавляй эти id в ответ, если их нет в Критериях)": facts,
        "Критерии": [{"id": c.id, "требование": c.text}
                     for c in rubric.criteria],
        "Результат автоматической проверки": [check.summary, *check.diagnostics],
    }, ensure_ascii=False)


def response_schema(rubric: Rubric) -> dict:
    """JSON-схема для структурированного вывода Ollama."""
    return {
        "type": "object",
        "properties": {
            "criteria": {
                "type": "array",
                "minItems": len(rubric.criteria), "maxItems": len(rubric.criteria),
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "integer", "enum": [c.id for c in rubric.criteria]},
                        "evidence": {"type": "string"},
                        "status": {"type": "string", "enum": ["met", "not_met"]},
                        "explanation": {"type": "string"},
                    },
                    "required": ["id", "evidence", "status", "explanation"],
                },
            },

        },
        "required": ["criteria"],
    }
