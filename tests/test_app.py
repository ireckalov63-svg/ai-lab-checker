import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
from backend import catalog, rubrics, llm
from backend.code_checks import check_code
from backend.validator import build_result


class Tests(unittest.TestCase):
    def test_ui(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(llm, "server_status", return_value="ready"):
            folder = Path(tmp)
            load = rubrics.load_rubrics
            create, archive = catalog.create, catalog.archive
            with patch.object(rubrics, "load_rubrics", lambda: load(folder)), \
                 patch("frontend.catalog.create", lambda *a, **kw: create(*a, directory=folder, **kw)), \
                 patch("frontend.catalog.archive", lambda uid: archive(uid, folder)):
                a = AppTest.from_file("../app.py", default_timeout=10).run()
                a.button(key="nav_labs").click().run()
                a.button[2].click().run()
                self.assertFalse(a.exception)
                a.text_input[0].set_value("Физика")
                a.text_input[1].set_value("Ток")
                for field, value in zip(a.text_area, ["Расчёт тока", "Формула", "Вывод", "2 А"]):
                    field.set_value(value)
                next(b for b in a.button if b.label=="Сохранить").click().run()
                self.assertFalse(a.exception)
                a.button(key="nav_check").click().run()
                self.assertIn("Физика — Ток", a.selectbox[0].options)
                a.text_area[0].set_value("I=2 А").run()
                with patch.object(llm, "ask_validated", return_value=({1:("met","Есть"),2:("not_met","Нет")},[])) as ask:
                    a.button(key="start").click().run()
                    self.assertIn("Формула",ask.call_args.args[0])
                    self.assertIn("2 А",ask.call_args.args[0])
                    self.assertEqual(a.session_state.job.result.verdict,"ready")
                a.button(key="nav_labs").click().run()
                next(b for b in a.button if b.label=="Удалить").click().run()
                a.button(key="confirm_delete").click().run()
                self.assertFalse(a.exception)
                self.assertFalse(load(folder).rubrics)
                self.assertEqual(len(list((folder/".archive").glob("*.json"))),1)

    def test_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            for required,optional in [("", "Вывод"),("Вывод"," вывод ")]:
                with self.assertRaises(ValueError):
                    catalog.create("X","Y","Z",required,optional,directory=Path(tmp))
            r=catalog.create("X","Y","Z","Дата","Вывод",directory=Path(tmp))
            with self.assertRaises(ValueError):
                catalog.create("x","y","Z","Вывод",directory=Path(tmp))
            result=build_result({1:("not_met","Нет даты"),2:("met","Есть")},[],r,check_code(".txt","ok"))
            self.assertEqual(result.verdict,"needs_revision")


