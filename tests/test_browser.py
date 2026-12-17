import json
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import PropertyMock, patch

import streamlit as st
from streamlit.testing.v1 import AppTest

from backend.pipeline import Progress, run_check
from backend.rubrics import Criterion, Rubric
from frontend.browser_ollama import BrowserClient


class CloudTransportTests(unittest.TestCase):
    def test_existing_site_and_local_entrypoints(self):
        site = "https://ai-lab-checker-ehwxhvtshxbn8jfdhkyh8e.streamlit.app/"
        local = "http://localhost:8501/"
        for entry, url, cloud in (
            ("app.py", site, True),
            ("app.py", local, False),
            ("streamlit_app.py", local, True),
        ):
            with self.subTest(entry=entry, url=url), patch.object(
                type(st.context), "url", new_callable=PropertyMock, return_value=url
            ), patch("backend.llm.server_status", return_value="ready") as probe:
                app = AppTest.from_file("../" + entry, default_timeout=15).run()
                self.assertFalse(app.exception)
                self.assertEqual("sandbox" in app.session_state, cloud)
                self.assertEqual(probe.called, not cloud)
                self.assertTrue(app.selectbox[0].options)

    lab = Rubric("test", "Тест", "", (".txt",), (Criterion(1, "Есть вывод", True),))

    def test_partial_does_not_consult_cloud_loopback(self):
        progress = Progress()
        with patch("backend.llm.server_status") as probe:
            run_check("a.txt", b"sample", self.lab, progress, cloud=True)
        probe.assert_not_called()
        self.assertEqual(progress.result.verdict, "pending")

    def test_browser_rechecks_and_rejects_stale_reply(self):
        client, progress = BrowserClient(), Progress()
        worker = threading.Thread(target=run_check, args=("a.txt", b"sample", self.lab, progress),
                                  kwargs={"client": client, "cloud": True}, daemon=True)
        worker.start()
        previous = "stale"
        for status in ("not_met", "met"):
            client.pending = client.requests.get(timeout=5)
            key, params, inbox = client.pending
            self.assertEqual(params["model"], "qwen2.5:7b")
            with patch("frontend.browser_ollama.bridge", return_value=SimpleNamespace(reply={"id": previous})):
                self.assertTrue(client.step())
                self.assertTrue(inbox.empty())
            content = json.dumps({"criteria": [{"id":1, "status":status,
                                   "explanation":"Проверено", "evidence":"sample"}]})
            value = {"id":key, "message":{"content":content}}
            with patch("frontend.browser_ollama.bridge", return_value=SimpleNamespace(reply=value)):
                self.assertFalse(client.step())
            previous = key
        worker.join(timeout=5)
        self.assertTrue(progress.finished)
        self.assertEqual(progress.result.verdict, "ready")
        self.assertIn("браузер", progress.meta.model)

