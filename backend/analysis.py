"""Консервативное распознавание простых алгоритмов над целочисленным списком.
Неподдерживаемые конструкции оставляем модели. Код студента не исполняется.
"""
import ast
import re
from dataclasses import dataclass, field


@dataclass
class Facts:
    array: list[int] | None = None
    values: dict = field(default_factory=dict)
    printed: set = field(default_factory=set)
    loop: bool = False
    output: bool = False
    direct: dict = field(default_factory=dict)


def name(node):
    if not isinstance(node, ast.Name):
        raise ValueError
    return node.id


def number(node):
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -number(node.operand)
    if isinstance(node, ast.Constant) and type(node.value) is int and node.value.bit_length() <= 64:
        return node.value
    raise ValueError


def inspect_list(tree):
    facts = Facts()
    array_name = None
    initial = {}
    reserved = {"sum", "max", "min", "print"}
    used = set()

    def aggregate(expr):
        if isinstance(expr, ast.Name):
            return facts.values[expr.id]
        if not isinstance(expr, ast.Call) or expr.keywords or len(expr.args) != 1:
            raise ValueError
        if name(expr.args[0]) != array_name:
            raise ValueError
        op = name(expr.func)
        result = {"sum": sum, "min": min, "max": max}[op](facts.array)
        return ("sum" if op == "sum" else "max", result)

    for stmt in tree.body:
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1:
            key = name(stmt.targets[0])
            if key in reserved or key in used:
                raise ValueError
            used.add(key)
            value = stmt.value
            if isinstance(value, ast.List) and not array_name and 0 < len(value.elts) <= 500:
                facts.array = [number(x) for x in value.elts]
                array_name = key
            elif isinstance(value, ast.Subscript) and name(value.value) == array_name and number(value.slice) == 0:
                initial[key] = facts.array[0]
            elif isinstance(value, ast.Call):
                facts.values[key] = aggregate(value)
            else:
                initial[key] = number(value)
        elif isinstance(stmt, ast.For) and not facts.loop and not stmt.orelse and name(stmt.iter) == array_name:
            item = name(stmt.target)
            if item in used or item in reserved:
                raise ValueError
            used.add(item)
            facts.loop = True
            for line in stmt.body:
                if isinstance(line, ast.AugAssign) and isinstance(line.op, ast.Add) and name(line.value) == item:
                    key = name(line.target)
                    facts.values[key] = ("sum", initial.pop(key) + sum(facts.array))
                elif isinstance(line, ast.If) and not line.orelse and len(line.body) == 1:
                    test, assign = line.test, line.body[0]
                    if not (isinstance(test, ast.Compare) and len(test.ops) == 1 and
                            isinstance(assign, ast.Assign) and len(assign.targets) == 1):
                        raise ValueError
                    key = name(assign.targets[0])
                    if (name(test.left), name(test.comparators[0]), name(assign.value)) != (item, key, item):
                        raise ValueError
                    op = {ast.Gt: max, ast.GtE: max, ast.Lt: min, ast.LtE: min}[type(test.ops[0])]
                    facts.values[key] = ("max", op([initial.pop(key), *facts.array]))
                else:
                    raise ValueError
        elif isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call) and name(stmt.value.func) == "print":
            if stmt.value.keywords:
                raise ValueError
            for arg in stmt.value.args:
                if isinstance(arg, ast.Constant) and type(arg.value) in (str, int):
                    continue
                kind, value = aggregate(arg)
                if facts.direct.setdefault(kind, value) != value:
                    raise ValueError
                facts.printed.add(kind)
            facts.output = True
        else:
            raise ValueError
    if len({op for op, _ in facts.values.values()}) != len(facts.values):
        raise ValueError
    return facts


def automatic(rubric, code, check):
    if check.method != "ast":
        return {}
    decisions = {}

    def mark(ok, reason):
        decisions[c.id] = ("met" if ok else "not_met", reason)

    requirements = [(c, " ".join(c.text.casefold().split()).rstrip(".")) for c in rubric.criteria]
    syntax = {
        "программа не содержит синтаксических ошибок и явных ошибок выполнения",
        "программа запускается без ошибок", "код не содержит синтаксических ошибок",
        "код не содержит явных ошибок синтаксиса и выполнения",
    }
    loop_rules = {"для обхода элементов массива используется явный цикл for или while",
                  "для обхода массива используется цикл"}
    name_rules = {"названия переменных понятны и отражают их назначение", "названия переменных понятные"}
    if check.failed:
        try:
            ast.parse(code)
        except SyntaxError as exc:
            loop_line = exc.lineno if (exc.msg == "expected ':'" and
                (exc.text or "").lstrip().startswith(("for ", "while "))) else None
        else:
            loop_line = None
        if loop_line:
            # На копии проверяем только вложенность после добавления одного двоеточия.
            # Синтаксис и результаты вычислений по-прежнему не засчитываются.
            lines = code.splitlines()
            lines[loop_line - 1] += ":"
            try:
                preview = ast.parse("\n".join(lines))
                inspect_list(preview)
            except (SyntaxError, ValueError, KeyError, RecursionError):
                pass
            else:
                if aligned(preview, lines):
                    for c, t in requirements:
                        if t == "код имеет логичную структуру и корректные отступы":
                            mark(True, "После добавления одного двоеточия на копии кода вложенность и отступы корректны.")
        for c, t in requirements:
            if t in syntax or c.auto == "compiles":
                mark(False, "Ошибка синтаксиса Python, " + check.diagnostics[0])
            elif t in loop_rules and loop_line:
                mark(False, f"Цикл указан, но в строке {loop_line} не хватает двоеточия в конце заголовка.")
            elif c.requires_compile or re.fullmatch(
                r"(сумма всех элементов массива вычисляется программно и равна|"
                r"максимальный элемент массива определяется программно и равен) -?\d+", t
            ):
                mark(False, "Сначала исправьте синтаксис. Подтвердить вычисление пока нельзя.")
        return decisions

    tree = ast.parse(code)
    try:
        facts = inspect_list(tree)
    except (ValueError, KeyError, RecursionError):
        return decisions
    # Не переносим выводы о конкретном массиве на другие задания или составные требования.
    array_rule = re.compile(
        r"(?:в программе )?создан (?:массив|список)(?:, содержащий элементы| из чисел)?"
        r" \[(-?\d+(?:,\s*-?\d+)*)\]")
    arrays = [m for _, t in requirements if (m := array_rule.fullmatch(t))]
    if len(arrays) != 1:
        return decisions
    expected = [int(x) for x in arrays[0].group(1).split(",")]
    values = dict(facts.values.values())
    for kind, val in facts.direct.items():
        if values.setdefault(kind, val) != val:
            return {}
    for c, t in requirements:
        if t == arrays[0].string:
            mark(facts.array == expected, f"В коде задан массив {facts.array}." if facts.array is not None
                 else "Массив отсутствует. Создайте список исходных значений.")
        elif t in name_rules and not any(isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
                                         for n in ast.walk(tree)):
            mark(False, "Переменные в работе не объявлены. Дайте имена исходным данным и результатам.")
        elif t in syntax:
            mark(True, "В разобранных операциях ошибок не найдено. Код не запускался.")
        elif t in loop_rules:
            mark(facts.loop, "Цикл for обходит исходный список." if facts.loop else
                 "Явного цикла нет. Для этого пункта используйте for или while.")
        elif (t == "код имеет логичную структуру и корректные отступы" and tree.body
              and all(isinstance(n, ast.Expr) for n in tree.body) and not facts.array):
            mark(True, "В коде только вызовы print() верхнего уровня. Вложенных блоков, требующих отступа, нет.")
        elif t == "код имеет логичную структуру и корректные отступы" and facts.array and values:
            # Только для полностью распознанной последовательности присваиваний,
            # вычислений и вывода с единообразной вложенностью.
            if aligned(tree, code.splitlines()):
                mark(True, "Данные заданы до вычислений. Структура блоков и отступы согласованы.")
        elif t == "сумма и максимальный элемент выводятся на экран":
            if facts.printed == {"sum", "max"}:
                mark(True, "Обе вычисленные величины переданы в print().")
            elif not facts.output:
                mark(False, "Нет вывода. Передайте оба результата в print().")
        else:
            for op, pattern, label, correct in (
                ("sum", r"сумма(?: всех)? элементов массива вычисляется программно и равна (-?\d+)", "Сумма", sum(expected)),
                ("max", r"максимальный элемент массива определяется программно и равен (-?\d+)", "Максимум", max(expected))
            ):
                target = re.fullmatch(pattern, t)
                if not target or int(target.group(1)) != correct:
                    continue
                if op not in values:
                    mark(False, f"{label} не вычисляется. Получите значение из элементов массива.")
                elif values[op] != correct:
                    hint = ("Проверьте начальное значение суммы и слагаемые." if op == "sum" else
                            "Проверьте направление сравнения и выбор наибольшего элемента.")
                    mark(False, f"{label} по коду — {values[op]}, ожидается {correct}. {hint}")
                else:
                    mark(True, f"{label} по коду — {correct}. Значение совпадает с заданием.")
    return decisions

def aligned(tree, lines):
    blocks = [n for n in ast.walk(tree) if isinstance(n, (ast.For, ast.If))]
    return all(n.body[0].lineno > n.lineno and n.body[0].col_offset == n.col_offset + 4
               for n in blocks) and not any("\t" in line for line in lines)
