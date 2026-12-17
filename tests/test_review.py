import json
import unittest
from unittest.mock import Mock
from backend.analysis import automatic
from backend.code_checks import check_code
from backend.pipeline import Progress, run_check
from backend.rubrics import Criterion, Rubric


def rubric(*texts):
    return Rubric("exercise", "Практика", "", (".py", ".txt"),
                  tuple(Criterion(i, t, True) for i, t in enumerate(texts, 1)))


ARRAY = rubric(
    "В программе создан массив, содержащий элементы [-5, -2, -4].",
    "Максимальный элемент массива определяется программно и равен -2.",
    "Сумма всех элементов массива вычисляется программно и равна -11.",
    "Сумма и максимальный элемент выводятся на экран.",
    "Для обхода массива используется цикл.",
    "Программа не содержит синтаксических ошибок и явных ошибок выполнения.",
)


def scores(code):
    return {i: x[0] for i, x in automatic(ARRAY, code, check_code(".py", code)).items()}


class AnalysisTests(unittest.TestCase):
    def test_loop(self):
        code = """data = [-5, -2, -4]
acc = 0
best = data[0]
for element in data:
    acc += element
    if element > best:
        best = element
print(acc, best)
"""
        self.assertEqual(scores(code), dict.fromkeys(range(1, 7), "met"))
        for change, expected in [(("acc = 0", "acc = 1"), 3), ((" > ", " < "), 2),
                                 (("print(acc, best)", ""), 4)]:
            actual = scores(code.replace(*change))
            self.assertEqual([i for i in actual if actual[i] == "not_met"], [expected])
        self.assertEqual(scores(code.replace("data:", "data"))[6], "not_met")

    def test_builtins_and_literal(self):
        self.assertEqual(scores("a=[-5,-2,-4]\nprint(sum(a),max(a))"),
                         {1:"met", 2:"met", 3:"met", 4:"met", 5:"not_met", 6:"met"})
        literal = scores("print('-11','-2')")
        for i in (1, 2, 3, 5):
            self.assertEqual(literal[i], "not_met")

    def test_fallback(self):
        self.assertEqual(scores("data = list(range(5))"), {})
        self.assertEqual(scores("raise RuntimeError('must never run')"), {})
        self.assertEqual(scores("sum=0\na=[1]\nprint(sum(a))"), {})
        self.assertEqual(scores("a=[1]\nprint(max(a))\na=[2]"), {})


class ReviewTests(unittest.TestCase):
    def test_only_disputed_rechecked(self):
        def answer(items):
            return {"message":{"content":json.dumps({"criteria":[dict(
                id=i,status=status,evidence=quote,explanation=reason
            ) for i,status,quote,reason in items]})}}
        client = Mock()
        client.chat.side_effect = [
            answer([(1,"met","12 В","Напряжение указано."),(2,"not_met","","Нет ответа.")]),
            answer([(2,"met","2 А","Есть сила тока.")])]
        p = Progress()
        run_check("answer.txt", "U=12 В, I=2 А".encode(), rubric("Дано напряжение", "Указан ток"), p, client)
        self.assertIsNone(p.error)
        self.assertEqual(p.result.verdict, "ready")
        self.assertFalse(p.result.recommendations)
        self.assertEqual(client.chat.call_count, 2)
        prompt = json.loads(client.chat.call_args.kwargs["messages"][1]["content"])
        self.assertEqual([i["id"] for i in prompt["Критерии"]], [2])
        self.assertIn("2 А", p.result.criteria[1].explanation)

