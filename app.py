import runpy
from pathlib import Path
from urllib.parse import urlsplit

import streamlit as st

root = Path(__file__).resolve().parent
host = urlsplit(st.context.url or "").hostname or ""
cloud = host.endswith(".streamlit.app") or Path("/mount/src") in root.parents

runpy.run_path(
    str(root / "frontend" / "app.py"),
    init_globals={"cloud": cloud},
    run_name="__main__",
)
