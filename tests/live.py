"""Запуск из корня проекта через python -m tests.live."""
import tempfile
from pathlib import Path
from backend import llm
from backend.catalog import create
from backend.pipeline import Progress, run_check
from backend.rubrics import load_rubrics

with tempfile.TemporaryDirectory() as tmp:
    folder = Path(tmp)
    create("Физика", "Закон Ома", "Найти ток при U=12 В и R=6 Ом.",
           "Записана формула для тока\nТок вычислен правильно с единицей измерения",
           "Есть вывод словами", "I=U/R=2 А", folder)
    r = load_rubrics(folder).rubrics[0]
    print(llm.server_status(), flush=True)
    for work, expected in [("I=U/R=12/6=2 А.", "ready"), ("I=U/R=12/6=5 А.", "needs_revision")]:
        p = Progress()
        run_check("answer.txt", work.encode(), r, p)
        print(p.error or [(c.status,c.explanation) for c in p.result.criteria], flush=True)
        assert p.result and p.result.verdict == expected

