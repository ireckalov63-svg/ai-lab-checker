import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
from backend import catalog, rubrics, llm
from backend.rules import evaluate, validate
from backend.pipeline import Progress, run_check


def ok(kind, expected, text, **opts):
    rule = dict(type=kind, expected=expected, **opts)
    validate(rule)
    return evaluate(rule, text, None)[0]


class Rules(unittest.TestCase):
    def test_numbers(self):
        for text in ("Ответ: 7 и 4.", "Ответ: 4; 7", "x₁ = 7\nx₂ = 4"):
            self.assertTrue(ok("number","4; 7",text,symbol="x"))
        for text in ("Ответ: 4 и 8", "Ответ: 4", "Ответ: 7; 4; 7"):
            self.assertFalse(ok("number","4; 7",text))
        self.assertFalse(ok("number","7; 4","Ответ: 4; 7",ordered=True))
        self.assertTrue(ok("number","-1,2","Ответ: −1.19",tolerance=0.02))

    def test_formula(self):
        self.assertTrue(ok("formula","S=a*b","S=b · a = 4 · 2 = 9",substitution=True))
        self.assertFalse(ok("formula","S=a*b","S=8",substitution=True))
        self.assertFalse(ok("formula","S=a*b; S=c^2","S=a*b\nS=b*a",minimum=2))
        self.assertTrue(ok("formula","S=a*b; S=c^2","S=b*a\nS=c²",minimum=2))
        self.assertFalse(ok("formula","S=a*b","S=b/a"))
        for bad in ["S=2**999999", "X=__import__('os')", "S=1/0"]:
            with self.assertRaises(ValueError):
                validate(dict(type="formula", expected=bad))

    def test_dimensions(self):
        self.assertTrue(ok("number", "I=2 А", "I=2 А\nP=U * I = 12 * 2 = 24 Вт"))
        self.assertTrue(ok("number","L=2 м","L=200 см"))
        self.assertTrue(ok("units","V=В; I=А","V=12000 мВ, I=3 А"))
        self.assertFalse(ok("units","V=В","V=12 А"))
        self.assertFalse(ok("units","V=В","V=12"))
        self.assertFalse(ok("section","Дано","Слово Дано в тексте"))
        self.assertTrue(ok("section","Дано","Дано: U=12 В"))

    def test_offline(self):
        with tempfile.TemporaryDirectory() as tmp:
            lab = catalog.create("A","B","C","Числа","Вывод",directory=Path(tmp),
                rules=[dict(type="number",expected="2; 7"),dict(type="section",expected="Вывод")])
            p=Progress()
            with patch.object(llm, "ask_validated") as ask:
                run_check("a.txt","Ответ: 7 и 2".encode(),lab,p)
                ask.assert_not_called()
            self.assertEqual(p.result.verdict,"ready")
            self.assertEqual(p.result.met_count,1)

    def test_create_and_edit(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(llm,"server_status",return_value="offline"):
            folder = Path(tmp)
            load = rubrics.load_rubrics
            with patch.object(rubrics,"load_rubrics",lambda:load(folder)), patch(
                "frontend.catalog.create",lambda *a,**kw:catalog.create(*a,**kw,directory=folder)):
                a = AppTest.from_file("../app.py",default_timeout=10).run()
                a.button(key="nav_labs").click().run()
                a.button[2].click().run()
                a.text_input[0].set_value("Предмет")
                a.text_input[1].set_value("Название")
                a.text_area[0].set_value("Задание")
                a.text_area[1].set_value("Результат")
                a.toggle[0].set_value(True).run()
                a.selectbox[0].set_value("number").run()
                a.text_input[2].set_value("8")
                next(b for b in a.button if b.label=="Сохранить").click().run()
                self.assertFalse(a.exception)
                self.assertEqual(load(folder).rubrics[0].criteria[0].rule["expected"],"8")
                next(b for b in a.button if b.label=="Настроить").click().run()
                a.text_input[0].set_value("9")
                next(b for b in a.button if b.label=="Сохранить настройки").click().run()
                self.assertFalse(a.exception)
                self.assertEqual(load(folder).rubrics[0].criteria[0].rule["expected"],"9")

