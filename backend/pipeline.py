"""Конвейер проверки: чтение → проверка кода → модель → валидация → итог.
Работает в фоновом потоке; интерфейс только читает объект Progress."""
from __future__ import annotations

import itertools
import logging
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime

from . import config
from .code_checks import CodeCheck, check_code
from .errors import CheckError, LLMFailure
from .analysis import automatic
from .rules import apply_rules
from .review import assess
from .readers import load_work
from .rubrics import Rubric
from .validator import CheckResult, build_result

log = logging.getLogger("labcheck.pipeline")

STAGES = [
    "Файл получен",
    "Проверка формата и чтение содержимого",
    "Проверка синтаксиса",
    "Передача данных локальной нейросети",
    "Анализ по критериям",
    "Сверка спорных оценок",
    "Формирование обратной связи",
]


class LLMGate:
    """Модель обслуживает один запрос за раз; остальные ждут в очереди (FIFO)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._cond = threading.Condition()
        self._queue: list[int] = []
        self._ids = itertools.count(1)

    def enter(self, on_position=None) -> int:
        ticket = next(self._ids)
        with self._cond:
            self._queue.append(ticket)
            while self._queue[0] != ticket or not self._lock.acquire(blocking=False):
                if on_position:
                    on_position(self._queue.index(ticket))  # сколько запросов впереди (включая выполняемый)
                self._cond.wait(timeout=0.5)
        if on_position:
            on_position(None)
        return ticket

    def leave(self, ticket: int) -> None:
        with self._cond:
            if ticket in self._queue:
                self._queue.remove(ticket)
            if self._lock.locked():
                self._lock.release()
            self._cond.notify_all()


GATE = LLMGate()


@dataclass
class Meta:
    filename: str
    rubric_title: str
    checked_at: str
    model: str
    code_check_method: str


@dataclass
class Progress:
    stage: int = 0                      # индекс активного этапа в STAGES
    queue_position: int | None = None   # None — не в очереди; N — запросов впереди
    finished: bool = False
    result: CheckResult | None = None
    meta: Meta | None = None
    error: CheckError | None = None
    started: float = field(default_factory=time.time)


def run_check(filename: str, data: bytes, rubric: Rubric, progress: Progress,
              client=None, gate: LLMGate = GATE, cloud=False) -> None:
    ticket = None
    try:
        progress.stage = 1
        work = load_work(filename, data, rubric.allowed_formats)

        progress.stage = 2
        code_info: CodeCheck = check_code(work.extension, work.text)

        progress.stage = 3
        facts = automatic(rubric, work.text, code_info)
        apply_rules(rubric, work.text, code_info, facts)

        def on_pos(pos):
            progress.queue_position = pos

        fully_automatic = len(facts) == len(rubric.criteria)
        partial = cloud and not fully_automatic and client is None
        if partial:
            parsed = {c.id: facts.get(c.id, ("pending", "Для оценки нужен сервер Ollama.")) for c in rubric.criteria}
            reviewed = 0
        elif fully_automatic:
            parsed, reviewed = facts, 0
        else:
            if not cloud:
                ticket = gate.enter(on_pos)
            progress.stage = 4
            parsed, reviewed = assess(rubric, work.text, code_info, facts, client, progress)
            if ticket is not None:
                gate.leave(ticket)
                ticket = None

        progress.stage = 6
        progress.result = build_result(parsed, [], rubric, code_info)
        for criterion in progress.result.criteria:
            if criterion.id in facts:
                criterion.source = "auto"
        if facts or reviewed:
            progress.result.notes.append(
                f"Автоматически оценено пунктов: {len(facts)}. Повторно проверено моделью: {reviewed}.")
        progress.meta = Meta(work.filename, rubric.title,
                             datetime.now().strftime("%d.%m.%Y, %H:%M"),
                             ("Автопроверка без ИИ" if fully_automatic or partial else ("qwen2.5:7b · браузер" if cloud else config.MODEL)), code_info.method)
    except CheckError as e:
        log.warning("check failed: %s (%s)", e.kind, e.detail)
        progress.error = e
    except Exception as e:  # непредвиденное — без трассировки для пользователя
        log.exception("unexpected failure")
        progress.error = LLMFailure(type(e).__name__)
    finally:
        if ticket is not None:
            gate.leave(ticket)
        progress.queue_position = None
        progress.finished = True
