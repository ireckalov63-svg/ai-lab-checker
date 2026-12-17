"""Правила берутся из JSON преподавателя, независимо от названия работы."""
import math
import re
from functools import lru_cache
from .expressions import normal, expression, same

TYPES = {"default":"Стандартная проверка", "text":"Текст · ИИ", "number":"Число или список",
         "formula":"Формула", "units":"Единицы измерения", "section":"Наличие раздела",
         "code":"Синтаксис кода"}
HINTS = {"number":"2; 3  или  I=2 А  или  a=1; b=-5",
         "formula":"P=U*I; P=U^2/R; P=I^2*R", "units":"I=А; P=Вт", "section":"Дано"}
NUM = r"[+-]?(?:\d+(?:[.,]\d+)?|[.,]\d+)(?:[eE][+-]?\d+)?"
NAME = r"[a-zA-Zа-яА-ЯёЁ]\w{0,30}"
ALIASES = dict(zip("А мА мкА кА В мВ кВ Вт мВт кВт МВт Ом кОм МОм м км см мм с мин ч кг г Н Дж кДж Гц Па м/с км/ч м/с^2 м^2 м^3".split(),
                   "A mA uA kA V mV kV W mW kW MW ohm kohm Mohm m km cm mm s min h kg g N J kJ Hz Pa m/s km/h m/s**2 m**2 m**3".split()))


@lru_cache(maxsize=1)
def registry():
    import pint
    return pint.UnitRegistry()


@lru_cache(maxsize=128)
def unit(text):
    text = ALIASES.get(text, text)
    if not re.fullmatch(r"[a-zA-Z]{1,16}(?:/[a-zA-Z]{1,16})?(?:\*\*[23])?", text):
        raise ValueError("Неизвестная единица измерения.")
    try:
        return registry().Unit(text)
    except (LookupError, ValueError, AttributeError) as exc:
        raise ValueError(f"Неизвестная единица {text}.") from exc


def quantity(s):
    m = re.fullmatch(f"({NUM})" + r"\s*([a-zA-Zа-яА-ЯёЁ]+(?:/[a-zA-Zа-яА-ЯёЁ]+)?(?:\^[23])?)?", s.strip())
    if not m:
        raise ValueError("Ожидается число с необязательной единицей.")
    value = float(m[1].replace(",", "."))
    if not math.isfinite(value):
        raise ValueError("Число вне диапазона.")
    return value, m[2] or ""


def parts(text):
    result = []
    for item in normal(text).split(";"):
        key, sep, value = item.partition("=")
        if not sep:
            result.append(("", key.strip()))
        elif re.fullmatch(NAME, key.strip()) and value.strip():
            result.append((key.strip(), value.strip()))
        else:
            raise ValueError("Используйте формат имя=значение.")
    return result


def validate(rule):
    if not isinstance(rule, dict) or rule.get("type","default") not in TYPES:
        raise ValueError("Выберите тип проверки.")
    kind = rule.get("type","default")
    if not isinstance(rule.get("symbol",""),str) or len(rule.get("symbol","")) > 20:
        raise ValueError("Проверьте обозначение для списка.")
    if kind not in HINTS:
        return
    value = rule.get("expected","")
    if not isinstance(value, str) or not value.strip() or len(value) > 400:
        raise ValueError("Заполните эталон критерия (до 400 символов).")
    if kind == "section":
        if not value.strip().rstrip(":"):
            raise ValueError("Укажите заголовок раздела.")
        return
    entries = parts(value)
    keys = [k for k,_ in entries]
    if kind == "formula":
        if len(set(keys)) != 1 or not keys[0]:
            raise ValueError("У формул должна быть одна левая часть, например P=U*I.")
        distinct = []
        for _, rhs in entries:
            expr = expression(rhs)
            if not any(same(expr, other) for other in distinct):
                distinct.append(expr)
        minimum = rule.get("minimum",1)
        if type(minimum) is not int or not 1 <= minimum <= min(12,len(distinct)):
            raise ValueError("Не хватает разных формул в эталоне.")
        return
    if any(keys) and (not all(keys) or len(set(keys)) != len(keys)):
        raise ValueError("Используйте разные имена или список без имён.")
    if kind == "units" and not all(keys):
        raise ValueError("Укажите величины, например I=А; P=Вт.")
    for key, rhs in entries:
        suffix = rhs if kind == "units" else quantity(rhs)[1]
        if suffix:
            if not key:
                raise ValueError("Укажите обозначение величины перед единицей, например I=2 А.")
            unit(suffix)
    tol = rule.get("tolerance", 0)
    if not isinstance(tol,(int,float)) or not math.isfinite(tol) or tol < 0:
        raise ValueError("Погрешность должна быть неотрицательной.")


def chains(text, key):
    # Начало следующего присваивания или разделитель завершает цепочку равенств.
    pattern = rf"(?<!\w){re.escape(key)}\s*=\s*"
    for line in text.splitlines():
        for m in re.finditer(pattern, line):
            # В выражении P = U * I = ... буква I не начинает присваивание.
            if line[:m.start()].rstrip().endswith(("*", "/", "+", "-", "^", "=", "(")):
                continue
            rhs = re.split(r";|,(?!\d)", line[m.end():], maxsplit=1)[0]
            yield [x.strip().rstrip(".") for x in rhs.split("=")]


def named(text, key):
    values = list(chains(text,key))
    if not values:
        raise ValueError(f"Не найдено значение {key}. Запишите {key} = число.")
    return values[-1][-1]


def answer_list(text, fallback):
    lines = re.findall(r"(?im)^\s*ответ\s*[:=]\s*(.+)$", text)
    if lines:
        answer = lines[-1].strip().rstrip(".")
        answer = re.sub(rf"(?<!\w){NAME}\s*=\s*", "", answer)
        return re.split(r"\s*;\s*|,\s+|\s+и\s+|\s+", answer)
    if fallback:
        vals = [row[-1] for row in chains(text, fallback)]
        if vals:
            return vals
        keys = re.findall(rf"(?<!\w)({re.escape(fallback)}\d+)\s*=", text)
        if keys:
            return [named(text, k) for k in dict.fromkeys(keys)]
    return [text.strip().rstrip(".")]


def numbers(rule, text):
    entries = parts(rule["expected"])
    wanted = [quantity(v) for _,v in entries]
    if entries[0][0]:
        raw = [named(text,k) for k,_ in entries]
    else:
        raw = answer_list(text,rule.get("symbol",""))
        if len(raw) != len(entries):
            return False, f"Ожидалось значений: {len(entries)}. Проверьте полноту ответа и разделители."
    actual = []
    for idx, token in enumerate(raw):
        val, suffix = quantity(token)
        target = wanted[idx][1] if idx < len(wanted) else ""
        if suffix and not target:
            raise ValueError("Ожидается числовой ответ без единиц.")
        if target and suffix:
            val = registry().Quantity(val,unit(suffix)).to(unit(target)).magnitude
        actual.append(val)
    expected = [n for n,_ in wanted]
    if not entries[0][0] and not rule.get("ordered"):
        expected.sort()
        actual.sort()
    tol = rule.get("tolerance",0)
    ok = len(actual)==len(expected) and all(math.isclose(a,b,abs_tol=tol,rel_tol=1e-12)
                                              for a,b in zip(actual,expected))
    return ok, "Получено " + "; ".join(raw) + ". Эталон — " + rule["expected"] + "."


def formulas(rule, text):
    entries = parts(rule["expected"])
    targets = [expression(v) for _,v in entries]
    found = []
    for row in chains(text, entries[0][0]):
        if rule.get("substitution") and not any(
                re.search(r"\d", v) and re.search(r"[\d)]\s*[-+*/^]", v)
                and not re.search(r"[a-zA-Zа-яА-Я]", v) for v in row[1:]):
            continue
        try:
            candidate = expression(row[0])
        except ValueError:
            continue
        if any(same(candidate, target) for target in targets) and not any(
                same(candidate, prev) for prev,_ in found):
            found.append((candidate,row[0]))
    minimum = rule.get("minimum",1)
    detail = ", ".join(v for _,v in found) or "нет совпадений"
    note = " с числовой подстановкой" if rule.get("substitution") else ""
    return len(found) >= minimum, f"Найдено разных формул{note} — {len(found)} из требуемых {minimum} ({detail})."


def evaluate(rule, text, check):
    kind = rule.get("type","default")
    text = normal(text)
    if kind == "code":
        if not check.performed:
            return False, "Загрузите файл .py или .java. Для Java требуется JDK."
        return check.ok, " ".join([check.summary, *check.diagnostics])
    if kind == "number":
        return numbers(rule,text)
    if kind == "units":
        found = []
        for key, target in parts(rule["expected"]):
            _, suffix = quantity(named(text,key))
            if not suffix or not unit(suffix).is_compatible_with(unit(target)):
                return False, f"Укажите для {key} единицу, совместимую с {target}."
            found.append(f"{key} — {suffix}")
        return True, ", ".join(found) + "."
    if kind == "section":
        heading = normal(rule["expected"]).rstrip(":")
        ok = bool(re.search(rf"(?im)^[ \t#]*{re.escape(heading)}[ \t]*(?::|$)", text))
        return ok, f"Заголовок «{heading}» " + ("найден." if ok else "не найден в начале строки.")
    if kind == "formula":
        return formulas(rule,text)
    raise ValueError("Неизвестное правило.")


def apply_rules(rubric,text,check,facts):
    for c in rubric.criteria:
        kind = c.rule.get("type","default")
        if kind == "default":
            continue
        if kind == "text":
            facts.pop(c.id,None)
            continue
        try:
            ok, reason = evaluate(c.rule,text,check)
        except (ValueError,TypeError,ArithmeticError,RecursionError) as exc:
            ok = False
            reason = str(exc) if isinstance(exc,ValueError) else "Проверьте формат ответа и совместимость единиц."
        facts[c.id] = ("met" if ok else "not_met", reason)

