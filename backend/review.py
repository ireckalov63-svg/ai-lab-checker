"""Второе чтение спорных оценок и согласование с проверяемыми фактами."""
import re
from dataclasses import replace
from . import llm
from .errors import InvalidModelResponse
from .prompt import build_user_prompt
from .validator import validate_response, _extract_json


def assess(rubric, code, check, facts, client, progress):
    def request(selected, context=None):
        quotes = {}

        def parse(raw):
            result = validate_response(raw, selected)
            for item in _extract_json(raw)["criteria"]:
                fragment = item.get("evidence")
                if not isinstance(fragment, str):
                    raise InvalidModelResponse("Пропущено поле evidence")
                quotes[item["id"]] = fragment.strip()
            return result

        prompt = build_user_prompt(selected, code, check, facts, context)
        parsed, _ = llm.ask_validated(prompt, selected, parse, client=client)
        return parsed, quotes

    remaining = tuple(c for c in rubric.criteria if c.id not in facts)
    parsed, quotes = request(replace(rubric, criteria=remaining))
    progress.stage = 5
    parsed.update(facts)
    # Отрицательные оценки, неподтверждённые цитаты и сомнительные
    # положительные ответы проверяем повторно в контексте всего задания.
    disputed = []
    for c in rubric.criteria:
        status, reason = parsed[c.id]
        quote = quotes.get(c.id)
        if c.id not in facts and (
            status == "not_met" or not quote or quote not in code or
            re.search(r"отсутствует|не выполнен|неверн|не хватает|ошибочн", reason, re.I)
        ):
            disputed.append(c)
    if disputed:
        context = [{"id": c.id, "критерий": c.text, "статус": parsed[c.id][0],
                    "пояснение": parsed[c.id][1]} for c in rubric.criteria]
        revised, updated = request(replace(rubric, criteria=tuple(disputed)), context)
        parsed.update(revised)
        quotes.update(updated)

    for c in rubric.criteria:
        if c.id in facts:
            continue
        status, reason = parsed[c.id]
        fragment = quotes.get(c.id, "")
        if fragment and fragment in code and len(fragment) <= 120:
            reason += f" Фрагмент работы: «{fragment}»."
        elif fragment and " ".join(fragment.split()) not in " ".join(code.split()):
            reason += " Цитата модели не подтверждена. Сверьте этот пункт вручную."
        parsed[c.id] = (status, reason)
    return parsed, len(disputed)

