"""Хранилище для одного процесса Streamlit."""
import json
import threading
import uuid
from pathlib import Path
from .rubrics import RUBRICS_DIR, load_rubrics, _parse

_lock = threading.Lock()
FORMATS = [".txt", ".md", ".docx", ".pdf", ".py", ".java"]


def normalized(value):
    return " ".join(value.casefold().split())


def create(subject, title, task, required, optional="", reference="", directory=RUBRICS_DIR, rules=None):
    subject, title, task, reference = (x.strip() for x in (subject, title, task, reference))
    if not subject or not title or not task:
        raise ValueError("Укажите предмет, название работы и задание.")
    criteria, seen = [], set()
    for critical, lines in ((True, required), (False, optional)):
        for text in lines.splitlines():
            text = text.strip()
            if not text:
                continue
            if len(text) > 250:
                raise ValueError("Сократите каждый критерий до 250 символов.")
            if normalized(text) in seen:
                raise ValueError("Уберите повторяющиеся критерии.")
            seen.add(normalized(text))
            criteria.append(dict(id=len(criteria)+1, text=text, is_critical=critical))
        if not criteria:
            raise ValueError("Добавьте хотя бы один обязательный критерий.")
    if len(criteria) > 12:
        raise ValueError("Допустимо до 12 критериев в сумме.")
    if rules is not None:
        attach_rules(criteria, rules)
    uid = "lab_" + uuid.uuid4().hex
    data = dict(id=uid, subject=subject, title=title, task=task, description=subject,
                reference=reference, allowed_formats=FORMATS, criteria=criteria)
    path = directory / (uid + ".json")
    rubric = _parse(data, path)
    with _lock:
        directory.mkdir(parents=True, exist_ok=True)
        for r in load_rubrics(directory).rubrics:
            if (normalized(subject), normalized(title)) == (normalized(r.subject), normalized(r.title)):
                raise ValueError("В этом предмете уже есть работа с таким названием.")
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        temp.replace(path)
    return rubric


def archive(uid, directory=RUBRICS_DIR):
    with _lock:
        item = next((r for r in load_rubrics(directory).rubrics if r.id == uid), None)
        if not item:
            raise ValueError("Лабораторная уже удалена.")
        folder = directory / ".archive"
        folder.mkdir(exist_ok=True)
        Path(item.path).rename(folder / (Path(item.path).stem + "_" + uuid.uuid4().hex + ".json"))



def attach_rules(criteria, rules):
    if len(criteria) != len(rules):
        raise ValueError("Обновите список критериев.")
    from .rules import validate
    for item, rule in zip(criteria, rules):
        try:
            validate(rule)
        except ValueError as exc:
            raise ValueError(f"Критерий {item['id']}. {exc}") from exc
        item["rule"] = rule


def update_rules(lab, rules):
    with _lock:
        path = Path(lab.path)
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if _parse(data, path) != lab:
            raise ValueError("Задание изменилось. Обновите страницу.")
        attach_rules(data["criteria"],rules)
        updated = _parse(data, path)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)
        return updated
