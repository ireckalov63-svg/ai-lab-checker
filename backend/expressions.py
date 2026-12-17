"""Ограниченная арифметика. Не передаём текст работы в eval, sympify или parse_expr."""
import ast
import re
from functools import lru_cache

TRANS = str.maketrans({"−":"-", "·":"*", "×":"*", "÷":"/", "²":"^2", "³":"^3",
                        "₁":"1", "₂":"2", "₃":"3", "₄":"4", "₅":"5"})


def normal(text):
    return text.translate(TRANS).strip()


@lru_cache(maxsize=256)
def expression(text):
    import sympy as sp
    if len(text) > 100:
        raise ValueError("Слишком длинная формула.")
    text = normal(text).replace("^", "**").replace(",", ".")
    if re.search(r"[a-zA-Z]{5,}",text):
        raise ValueError("Используйте однобуквенные переменные.")
    # Однобуквенные переменные. Записи 4ac и 4*a*c эквивалентны.
    text = re.sub(r"(?<=[\da-zA-Z)])(?=[a-zA-Z(])", "*", text)
    if not re.fullmatch(r"[a-zA-Z0-9*/+(). \-]+", text):
        raise ValueError("Неподдерживаемые символы в формуле.")
    try:
        tree = ast.parse(text, mode="eval").body
    except SyntaxError:
        raise ValueError("Проверьте запись формулы.") from None
    if sum(1 for _ in ast.walk(tree)) > 52:
        raise ValueError("Слишком сложная формула.")

    def visit(n):
        if isinstance(n, ast.Name) and len(n.id) == 1:
            return sp.Symbol(n.id)
        if isinstance(n, ast.Constant) and type(n.value) in (int, float) and abs(n.value) <= 10**12:
            return sp.Rational(str(n.value))
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            return -visit(n.operand)
        if isinstance(n, ast.BinOp):
            if isinstance(n.op, ast.Pow):
                if (isinstance(n.right, ast.Constant) and type(n.right.value) is int
                        and 0 <= n.right.value <= 6 and
                        isinstance(n.left, (ast.Name, ast.Constant))):
                    return visit(n.left) ** n.right.value
                raise ValueError("Допустимы степени отдельных переменных от 0 до 6.")
            a, b = visit(n.left), visit(n.right)
            if isinstance(n.op, ast.Add):
                return a + b
            if isinstance(n.op, ast.Sub):
                return a - b
            if isinstance(n.op, ast.Mult):
                return a * b
            if isinstance(n.op, ast.Div) and b != 0:
                return a / b
        raise ValueError("Проверьте операции и знаменатель.")

    return visit(tree)


def same(a, b):
    import sympy as sp
    return a == b or (a.free_symbols == b.free_symbols and sp.cancel(a - b) == 0)

