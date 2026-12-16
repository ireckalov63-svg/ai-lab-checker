"""Streamlit browser transport. Each request belongs to a single check in one session."""
import queue
import uuid
from pathlib import Path
import streamlit as st
from backend import config

bridge = st.components.v2.component(
    "lab_local_ollama", js=Path(__file__).with_name("ollama.js").read_text(encoding="utf-8")
)


class BrowserClient:
    def __init__(self):
        self.requests = queue.Queue()
        self.pending = None

    def chat(self, **params):
        inbox = queue.Queue(maxsize=1)
        self.requests.put((uuid.uuid4().hex, params, inbox))
        try:
            result = inbox.get(timeout=config.LLM_TIMEOUT_S + 15)
        except queue.Empty:
            raise TimeoutError("Browser timeout") from None
        if result.get("error"):
            raise ConnectionError("Local Ollama request failed")
        return result

    def step(self):
        if not self.pending:
            try:
                self.pending = self.requests.get_nowait()
            except queue.Empty:
                return False
        key, params, inbox = self.pending
        response = bridge(key="chat_" + key, data={"id":key, "request":params,
                          "timeout":config.LLM_TIMEOUT_S * 1000}, on_reply_change=lambda: None)
        value = response.reply
        if isinstance(value, dict) and value.get("id") == key:
            inbox.put_nowait(value)
            self.pending = None
            return False
        return True

